//! Detail-page artwork already present in browsing results. Never resolves metadata.
use plx_data::pms::PmsMovie;
use plx_ui::artwork_warm::Artwork;

pub fn for_item(item: &PmsMovie) -> Option<Artwork<'_>> {
    if !matches!(item.kind, 0 | 1 | 3) { return None; }
    Some(Artwork {
        server: item.sid.raw(), item: &item.rk,
        backdrop: if item.kind == 3 && !item.still.is_empty() { &item.still } else { &item.art },
        logo: item.logo.as_deref().unwrap_or(&item.rk),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn episode_warms_its_still_and_preserves_known_missing_logo() {
        let item = PmsMovie { kind: 3, rk: "ep".into(), art: "show-art".into(),
            still: "episode-still".into(), logo: Some(String::new()), ..Default::default() };
        let art = for_item(&item).unwrap();
        assert_eq!(art.backdrop, "episode-still");
        assert_eq!(art.logo, "");
    }
    #[test]
    fn legacy_movie_uses_rating_key_and_seasons_are_not_speculated() {
        let mut item = PmsMovie { rk: "movie".into(), art: "movie-art".into(), ..Default::default() };
        assert_eq!(for_item(&item).unwrap().logo, "movie");
        item.kind = 2;
        assert!(for_item(&item).is_none());
    }
}
