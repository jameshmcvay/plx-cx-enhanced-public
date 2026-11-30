//! Read-only CX readiness in this process's namespace. No LS2, root worker or NAS access.
//! A receipt is necessary but insufficient: hash the actual library/plugin/registry views,
//! and reject already mapped libraries from a different inode. Metadata caches hashes only;
//! every call re-stats the files, so standby/relaunch cannot keep a cached positive alive.
use crate::tv::dts::Readiness;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::os::unix::fs::MetadataExt;
use std::io::Read;

const ARC: &str = "bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48";
const PLUGINS: &[(&str, &str)] = &[
    ("libgstdecproxy.so", "6a1d50a6d01bf26e68ee2afc113940bd89ddb1d7bafdc22efd18cf62e6ddd6bb"),
    ("libgstfakedec.so", "39a09f59289b98a535051e9951fe9f5bc6a32d3d3d51f3259b39e10b05890a46"),
    ("libgstlxaudiodec.so", "758cc40e0d24bf0b8f14d04b19cf8d655848667d2918e7ed90e77c40f2604326"),
    ("libgstmatroska.so", "2ad74a626daf6af2961a951777ad4addbf2ef0461cbcfb703bb12345d791d955"),
    ("libgstdtsparse.so", "9f6229c5cd654367d18994ab8240c40e63f0648c7f7dbb1de246d63488107460"),
];

#[derive(PartialEq, Eq, Clone)]
struct Identity { dev: u64, inode: u64, len: u64, modified: (i64, i64), changed: (i64, i64) }
fn identity(m: &std::fs::Metadata) -> Identity {
    Identity { dev: m.dev(), inode: m.ino(), len: m.len(), modified: (m.mtime(), m.mtime_nsec()), changed: (m.ctime(), m.ctime_nsec()) }
}
#[derive(Default)]
struct HashCache(Vec<(PathBuf, Identity, String)>);
impl HashCache {
    fn matches(&mut self, path: &Path, expected: &str) -> Option<Identity> {
        let metadata = std::fs::metadata(path).ok()?;
        if !metadata.is_file() || metadata.len() > 16 * 1024 * 1024 { return None; }
        let before = identity(&metadata);
        if let Some((_, _, hash)) = self.0.iter().find(|(p, i, _)| p == path && i == &before) {
            return (hash == expected).then_some(before);
        }
        let mut file = std::fs::File::open(path).ok()?;
        if identity(&file.metadata().ok()?) != before { return None; }
        let mut hash = plx_base::sha256::Sha256::new();
        let mut buffer = [0; 8192];
        loop {
            let n = file.read(&mut buffer).ok()?;
            if n == 0 { break; }
            hash.update(&buffer[..n]);
        }
        if identity(&file.metadata().ok()?) != before || identity(&std::fs::metadata(path).ok()?) != before { return None; }
        let actual = hash.finish().iter().map(|b| format!("{b:02x}")).collect::<String>();
        self.0.retain(|(p, _, _)| p != path);
        // Fixed set of files only; no server-controlled paths enter this cache.
        if self.0.len() >= 8 { self.0.clear(); }
        self.0.push((path.into(), before.clone(), actual.clone()));
        (actual == expected).then_some(before)
    }
}

fn compatible_mapping(maps: &str, name: &str, expected: &Identity) -> bool {
    maps.lines().filter(|line| line.split_whitespace().nth(5).is_some_and(|p| p.ends_with(name))).all(|line| {
        let parts = line.split_whitespace().collect::<Vec<_>>();
        // Do not accept a deleted old inode merely because the path still looks right.
        if parts.len() != 6 || parts[4].parse::<u64>().ok() != Some(expected.inode) { return false; }
        let Some((major, minor)) = parts[3].split_once(':') else { return false; };
        let (Ok(major), Ok(minor)) = (u64::from_str_radix(major, 16), u64::from_str_radix(minor, 16)) else { return false; };
        // Linux dev_t encoding. Host fixtures exercise it without opening a device.
        let dev = (minor & 0xff) | (major << 8) | ((minor & !0xff) << 12);
        dev == expected.dev
    })
}

fn receipt_target_matches(receipt: &serde_json::Value, app_id: &str) -> bool {
    receipt["schema"] == 2 && receipt["target"] == app_id
        && receipt["firmware"] == "04.64.00" && receipt["arc_sha256"] == ARC
}

fn inspect(root: &Path, cache: &mut HashCache) -> Option<()> {
    let receipt_path = root.join("tmp/plx-cx-audio/ready.json");
    let metadata = std::fs::symlink_metadata(&receipt_path).ok()?;
    if !metadata.is_file() || metadata.uid() != 0 || metadata.mode() & 0o022 != 0 || metadata.len() > 4096 { return None; }
    let receipt: serde_json::Value = serde_json::from_slice(&std::fs::read(receipt_path).ok()?).ok()?;
    if !receipt_target_matches(&receipt, plx_base::paths::app_id()) { return None; }
    let registry = receipt["registry_sha256"].as_str()?;
    if registry.len() != 64 || !registry.bytes().all(|b| b.is_ascii_hexdigit()) { return None; }
    let maps = std::fs::read_to_string(root.join("proc/self/maps")).ok()?;
    let lib = cache.matches(&root.join("usr/lib/liblxa.so.2.0.0"), ARC)?;
    if !compatible_mapping(&maps, "liblxa.so.2.0.0", &lib) { return None; }
    for (name, hash) in PLUGINS {
        if receipt["plugins"][*name] != *hash { return None; }
        let id = cache.matches(&root.join("usr/lib/gstreamer-1.0").join(name), hash)?;
        if !compatible_mapping(&maps, name, &id) { return None; }
    }
    cache.matches(&root.join("mnt/lg/flash/data/gst_1_0_registry.arm.bin"), registry)?;
    Some(())
}

pub fn read() -> Readiness {
    // Protect the CX even in an ordinary (unbundled) fork build. Other TVs retain their
    // native codec policy. Scope is hardware identity, not a persisted user preference.
    if cfg!(not(all(target_arch = "arm", target_os = "linux", not(feature = "hostsim"), not(feature = "test-support")))) {
        return Readiness::Unmanaged;
    }
    static SCOPE: OnceLock<bool> = OnceLock::new();
    let scope = match SCOPE.get() {
        Some(value) => *value,
        None => {
            let info = std::fs::read("/var/run/nyx/device_info.json").ok()
                .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok());
            let Some(product) = info.as_ref().and_then(|v| v["product_id"].as_str()) else {
                return Readiness::Unknown; // retry later; a missing startup file is not a different TV
            };
            let value = product == "OLED55CX6LA";
            let _ = SCOPE.set(value);
            value
        }
    };
    if !scope { return Readiness::Unmanaged; }
    static CACHE: OnceLock<Mutex<HashCache>> = OnceLock::new();
    let Ok(mut cache) = CACHE.get_or_init(|| Mutex::new(HashCache::default())).lock() else { return Readiness::Unknown; };
    if inspect(Path::new("/"), &mut cache).is_some() { Readiness::Ready } else { Readiness::NotReady }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn readiness_receipt_belongs_to_the_running_install() {
        for target in ["com.beb.plxnative", "com.beb.plxnative.debug"] {
            let receipt = serde_json::json!({"schema":2,"target":target,"firmware":"04.64.00","arc_sha256":ARC});
            assert!(receipt_target_matches(&receipt, target));
            let other = if target.ends_with(".debug") { "com.beb.plxnative" } else { "com.beb.plxnative.debug" };
            assert!(!receipt_target_matches(&receipt, other));
        }
    }
    #[test]
    fn stale_or_deleted_mapping_cannot_be_repaired_by_path_alone() {
        let id = Identity { dev: 0xb31c, inode: 123, len: 1, modified: (0,0), changed: (0,0) };
        let maps = "1000-2000 r-xp 00000000 b3:1c 123 /usr/lib/liblxa.so.2.0.0";
        assert!(compatible_mapping(maps, "liblxa.so.2.0.0", &id));
        assert!(!compatible_mapping(&maps.replace("123", "124"), "liblxa.so.2.0.0", &id));
        assert!(!compatible_mapping(&(maps.to_owned() + " (deleted)"), "liblxa.so.2.0.0", &id));
        assert!(!compatible_mapping(&maps.replace("b3:1c", "b3:1d"), "liblxa.so.2.0.0", &id));
        assert!(compatible_mapping("", "liblxa.so.2.0.0", &id), "not loaded yet is allowed");
    }
    #[test]
    fn cache_rechecks_files_after_replacement_and_removal() {
        let root = std::env::temp_dir().join(format!("plx-audio-hash-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        let p = root.join("library");
        std::fs::write(&p, b"good").unwrap();
        let expected = plx_base::sha256::sha256(b"good").iter().map(|b| format!("{b:02x}")).collect::<String>();
        let mut cache = HashCache::default();
        assert!(cache.matches(&p, &expected).is_some());
        std::fs::write(root.join("replacement"), b"bad!").unwrap();
        std::fs::rename(root.join("replacement"), &p).unwrap();
        assert!(cache.matches(&p, &expected).is_none());
        std::fs::remove_file(&p).unwrap();
        assert!(cache.matches(&p, &expected).is_none());
        std::fs::remove_dir(root).unwrap();
    }
}
