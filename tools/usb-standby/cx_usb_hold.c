// SPDX-License-Identifier: GPL-2.0-only
/* One-cycle RAM-only experiment. No boot integration. Loads inert. */
#include "cx_usb_adapter_abi.h"
#include "policy.h"
#include "patch_transaction.h"
#include <linux/delay.h>
#include <linux/jiffies.h>
#include <linux/kthread.h>
#include <linux/suspend.h>

#define CALL_ADDRESS 0xffffffc00051e824UL
#define STOCK_CALL 0x97fffecfU

static bool retain;
/* 0: no adapter hooks; 1: forward-only qualification; 2: retain power. */
static unsigned int adapter_mode;
static unsigned int timeout_seconds = 900;
module_param(retain, bool, 0444);
module_param(adapter_mode, uint, 0444);
module_param(timeout_seconds, uint, 0444);

static struct device *target_dev;
static struct lg1k_usbphy *target_phy;
static struct mutex *suspend_mutex;
static struct task_struct *expiry_task;
static int (*patch_sync)(void *[], u32 [], int);
static int (*original_vbus)(struct lg1k_usbphy *, int);
static int (*original_phy_write)(struct usbnet *, u8, u16, u16, void *);
static int (*original_clock_write)(struct usbnet *, u8, u16, u16, u16, void *, int);
static struct usb_device *adapter_device;
static struct usbnet *target_net;
static bool ready, armed, normal_suspend, installed, pinned;
static unsigned long deadline;
static unsigned int skipped, phy_seen, clock_seen, phy_skipped, clock_skipped;
static int last_error;

static struct cx_patch_site sites[] = {
	{CALL_ADDRESS, STOCK_CALL, 0},
	{0xffffffc0004f7200UL, 0x97fffb9eU, 0},
	{0xffffffc0004f7224UL, 0x97fff8d9U, 0},
};
static unsigned int site_count;

static unsigned int read_patch_word(unsigned long address)
{
	return READ_ONCE(*(u32 *)address);
}

static int write_patch_words(const unsigned long *addresses,
			     const unsigned int *words, unsigned int count)
{
	void *destinations[CX_MAX_PATCH_SITES];
	u32 instructions[CX_MAX_PATCH_SITES];
	unsigned int i;
	if (!count || count > CX_MAX_PATCH_SITES)
		return -EINVAL;
	for (i = 0; i < count; i++) {
		destinations[i] = (void *)addresses[i];
		instructions[i] = words[i];
	}
	return patch_sync(destinations, instructions, count);
}

static bool adapter_matches(struct usbnet *net)
{
	/* The in-flight argument is owned by the stock driver. The saved pointer
	 * alone is insufficient after a disconnect/rebind; also check its udev. */
	return net && net == target_net && READ_ONCE(net->udev) == adapter_device;
}

static noinline int hold_phy_write(struct usbnet *net, u8 command, u16 reg,
				  u16 index, void *data)
{
	if (data && cx_keep_adapter_power(READ_ONCE(armed),
		READ_ONCE(normal_suspend), adapter_matches(net), command, reg,
		index, 2, 1, *(u16 *)data)) {
		WRITE_ONCE(phy_seen, READ_ONCE(phy_seen) + 1);
		if (adapter_mode == 2) {
			WRITE_ONCE(phy_skipped, READ_ONCE(phy_skipped) + 1);
			pr_info("cx_usb_hold: retained target ASIX PHY power\n");
			return 2;
		}
	}
	return original_phy_write(net, command, reg, index, data);
}

static noinline int hold_clock_write(struct usbnet *net, u8 command, u16 reg,
				    u16 index, u16 size, void *data, int in_pm)
{
	if (data && size == 1 && cx_keep_adapter_power(
		READ_ONCE(armed), READ_ONCE(normal_suspend), adapter_matches(net),
		command, reg, index, size, in_pm, *(u8 *)data)) {
		WRITE_ONCE(clock_seen, READ_ONCE(clock_seen) + 1);
		if (adapter_mode == 2) {
			WRITE_ONCE(clock_skipped, READ_ONCE(clock_skipped) + 1);
			pr_info("cx_usb_hold: retained target ASIX clock\n");
			return 1;
		}
	}
	return original_clock_write(net, command, reg, index, size, data, in_pm);
}

static noinline int hold_vbus(struct lg1k_usbphy *phy, int requested)
{
	/* Do not dereference a non-target here; the original helper owns that case. */
	if (phy == target_phy && retain &&
	    cx_keep_vbus(READ_ONCE(armed), READ_ONCE(normal_suspend), 1,
			phy->id, phy->ctl_gpio, phy->ocd_gpio, requested)) {
		WRITE_ONCE(skipped, READ_ONCE(skipped) + 1);
		pr_info("cx_usb_hold: retained suspend VBUS request for PHY2 GPIO90\n");
		return 0;
	}
	return original_vbus(phy, requested);
}

/* Caller holds pm_mutex; PM notifier callbacks already run under that mutex. */
static int restore_locked(void)
{
	int result;
	WRITE_ONCE(normal_suspend, false);
	WRITE_ONCE(armed, false); /* Forward every call even if restoration fails. */
	if (!installed)
		return 0;
	result = cx_restore_owned(sites, site_count, read_patch_word, write_patch_words);
	if (!result)
		WRITE_ONCE(installed, false);
	WRITE_ONCE(last_error, result);
	pr_info("cx_usb_hold: restore=%d installed=%d skipped=%u phy=%u clock=%u\n",
		result, installed, skipped, phy_skipped, clock_skipped);
	return result;
}

static int arm_locked(void)
{
	struct device *dev;
	struct lg1k_usbphy *phy;
	struct usb_device *usb;
	struct usbnet *net;
	void *addresses[ARRAY_SIZE(sites)];
	u32 words[ARRAY_SIZE(sites)];
	unsigned int i;
	int result;
	if (installed || pinned)
		return -EBUSY; /* Explicit cancel/release is required between trials. */
	result = cx_qualify(&dev, &phy);
	if (result)
		return result;
	if (dev != target_dev || phy != target_phy) {
		put_device(dev);
		return -ESTALE;
	}
	put_device(dev);
	if (adapter_mode) {
		result = adapter_qualify(&usb, &net);
		if (result)
			return result;
		if (usb != adapter_device || net != target_net)
			result = -ESTALE;
		usb_put_dev(usb);
		if (result)
			return result;
	}
	for (i = 0; i < site_count; i++) {
		if (READ_ONCE(*(u32 *)sites[i].address) != sites[i].stock)
			return -ESTALE;
		addresses[i] = (void *)sites[i].address;
		words[i] = sites[i].hook;
	}
	if (!try_module_get(THIS_MODULE))
		return -ENODEV;
	pinned = true;
	WRITE_ONCE(skipped, 0);
	WRITE_ONCE(phy_seen, 0);
	WRITE_ONCE(clock_seen, 0);
	WRITE_ONCE(phy_skipped, 0);
	WRITE_ONCE(clock_skipped, 0);
	WRITE_ONCE(normal_suspend, false);
	/* Assume reachable until the original instruction is positively restored. */
	WRITE_ONCE(installed, true);
	result = patch_sync(addresses, words, site_count);
	for (i = 0; i < site_count; i++)
		if (READ_ONCE(*(u32 *)sites[i].address) != sites[i].hook && !result)
			result = -EIO;
	if (result) {
		WRITE_ONCE(last_error, result);
		restore_locked();
		return result; /* Keep pin until explicit cancellation confirms rollback. */
	}
	deadline = jiffies + timeout_seconds * HZ;
	WRITE_ONCE(last_error, 0);
	WRITE_ONCE(armed, true);
	pr_info("cx_usb_hold: armed retain=%d adapter=%d timeout=%u; normal suspend only\n",
		retain, adapter_mode, timeout_seconds);
	return 0;
}

static int control_set(const char *value, const struct kernel_param *unused)
{
	int result;
	bool release_pin = false;
	(void)unused;
	if (!READ_ONCE(ready))
		return -EAGAIN;
	if (!sysfs_streq(value, "arm") && !sysfs_streq(value, "cancel"))
		return -EINVAL;
	/* No waiting inside a userspace parameter write while the freezer starts. */
	if (!mutex_trylock(suspend_mutex))
		return -EBUSY;
	if (sysfs_streq(value, "arm")) {
		result = arm_locked();
	} else {
		result = restore_locked();
		if (!result && !installed && pinned) {
			pinned = false;
			release_pin = true;
		}
	}
	mutex_unlock(suspend_mutex);
	/* sysfs keeps this parameter callback alive through its return. */
	if (release_pin)
		module_put(THIS_MODULE);
	return result;
}

static int status_get(char *buffer, const struct kernel_param *unused)
{
	(void)unused;
	return scnprintf(buffer, PAGE_SIZE,
		"ready=%d retain=%d armed=%d normal=%d installed=%d pinned=%d skipped=%u error=%d adapter=%d phy=%u clock=%u sites=%u phy_seen=%u clock_seen=%u",
		READ_ONCE(ready), retain, READ_ONCE(armed), READ_ONCE(normal_suspend),
		READ_ONCE(installed), READ_ONCE(pinned), READ_ONCE(skipped), READ_ONCE(last_error),
		adapter_mode, READ_ONCE(phy_skipped), READ_ONCE(clock_skipped), site_count,
		READ_ONCE(phy_seen), READ_ONCE(clock_seen));
}
static const struct kernel_param_ops control_ops = { .set = control_set };
static const struct kernel_param_ops status_ops = { .get = status_get };
module_param_cb(control, &control_ops, NULL, 0200);
module_param_cb(status, &status_ops, NULL, 0444);

static int power_event(struct notifier_block *nb, unsigned long event, void *data)
{
	(void)nb;
	(void)data;
	if (!installed)
		return NOTIFY_DONE;
	if (event == PM_SUSPEND_PREPARE && armed && time_before(jiffies, deadline)) {
		WRITE_ONCE(normal_suspend, true);
	} else {
		/* Includes aborted suspend, post-resume and every hibernate/restore event. */
		restore_locked();
	}
	return NOTIFY_DONE; /* Never veto or force a power transition. */
}
static struct notifier_block power_notifier = { .notifier_call = power_event };

static int expire(void *unused)
{
	(void)unused;
	while (!kthread_should_stop()) {
		msleep(250);
		if (READ_ONCE(armed) && mutex_trylock(suspend_mutex)) {
			if (armed && time_after_eq(jiffies, deadline))
				restore_locked();
			mutex_unlock(suspend_mutex);
		}
	}
	return 0;
}

static int __init hold_init(void)
{
	int result;
	unsigned int i;
	unsigned long hooks[] = {(unsigned long)hold_vbus,
		(unsigned long)hold_phy_write, (unsigned long)hold_clock_write};
	BUILD_BUG_ON(sizeof(struct notifier_block) != 24);
	BUILD_BUG_ON(offsetof(struct notifier_block, next) != 8);
	BUILD_BUG_ON(offsetof(struct notifier_block, priority) != 16);
	BUILD_BUG_ON(sizeof(struct kernel_param) != 40);
	BUILD_BUG_ON(offsetof(struct kernel_param, ops) != 16);
	BUILD_BUG_ON(offsetof(struct kernel_param, arg) != 32);
	BUILD_BUG_ON(offsetof(struct kernel_param_ops, set) != 8);
	BUILD_BUG_ON(offsetof(struct kernel_param_ops, get) != 16);
	if (timeout_seconds < 5 || timeout_seconds > 900 || adapter_mode > 2)
		return -EINVAL;
	result = cx_qualify(&target_dev, &target_phy);
	if (result)
		return result;
	if (adapter_mode) {
		result = adapter_qualify(&adapter_device, &target_net);
		if (result)
			goto fail_device;
	}
	suspend_mutex = (void *)kallsyms_lookup_name("pm_mutex");
	patch_sync = (void *)kallsyms_lookup_name("aarch64_insn_patch_text_sync");
	original_vbus = (void *)kallsyms_lookup_name("lg1k_usbphy_set_vbus");
	original_phy_write = (void *)kallsyms_lookup_name("ax88179_write_cmd_nopm.part.6");
	original_clock_write = (void *)kallsyms_lookup_name("__ax88179_write_cmd");
	site_count = adapter_mode ? ARRAY_SIZE(sites) : 1;
	for (i = 0; i < site_count; i++) {
		if (!cx_encode_bl(sites[i].address, hooks[i], &sites[i].hook)) {
			result = -ERANGE;
			goto fail_adapter;
		}
	}
	result = register_pm_notifier(&power_notifier);
	if (result)
		goto fail_adapter;
	expiry_task = kthread_run(expire, NULL, "cx-usb-expiry");
	if (IS_ERR(expiry_task)) {
		unregister_pm_notifier(&power_notifier);
		result = PTR_ERR(expiry_task);
		goto fail_adapter;
	}
	WRITE_ONCE(ready, true);
	pr_info("cx_usb_hold: loaded inert retain=%d adapter=%d; awaiting explicit arm\n",
		retain, adapter_mode);
	return 0;
fail_adapter:
	if (adapter_device)
		usb_put_dev(adapter_device);
fail_device:
	put_device(target_dev);
	return result;
}

static void __exit hold_exit(void)
{
	/* An installed branch owns a module reference and prevents this exit. */
	WRITE_ONCE(ready, false);
	unregister_pm_notifier(&power_notifier);
	kthread_stop(expiry_task);
	if (adapter_device)
		usb_put_dev(adapter_device);
	put_device(target_dev);
	pr_info("cx_usb_hold: unloaded\n");
}
module_init(hold_init);
module_exit(hold_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Explicitly armed, one-cycle CX USB VBUS retention experiment");
