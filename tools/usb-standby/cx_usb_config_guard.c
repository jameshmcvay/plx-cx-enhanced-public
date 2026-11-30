// SPDX-License-Identifier: GPL-2.0-only
/* Explicitly armed experiment using driver registration APIs, not text patches. */
#include "cx_usb_config_abi.h"
#include "config_policy.h"
#include <linux/delay.h>
#include <linux/jiffies.h>
#include <linux/kthread.h>

static bool correct;
static unsigned int timeout_seconds = 900;
module_param(correct, bool, 0444);
module_param(timeout_seconds, uint, 0444);

static struct usb_driver *stock;
static struct usb_device *root_hub;
static int (*stock_probe)(struct usb_interface *, const struct usb_device_id *);
static const char *stock_module_name;
static struct mutex *suspend_mutex;
static struct task_struct *expiry_task;
static char serial[65];
static bool ready, enabled, changed, registered = true, pinned;
static unsigned long deadline;
static int last_error;
static atomic_t attempts = ATOMIC_INIT(0), queued = ATOMIC_INIT(0);
static atomic_t forwarded = ATOMIC_INIT(0), refused = ATOMIC_INIT(0);

static bool target_matches(struct usb_device *dev)
{
	return dev->parent == root_hub &&
		!strcmp(dev_name(&dev->dev), "4-1") &&
		le16_to_cpu(dev->descriptor.idVendor) == 0x0b95 &&
		le16_to_cpu(dev->descriptor.idProduct) == 0x1790 &&
		le16_to_cpu(dev->descriptor.bcdDevice) == 0x0200 &&
		dev->serial && !strcmp(dev->serial, serial);
}

static int guarded_probe(struct usb_interface *intf, const struct usb_device_id *id)
{
	struct usb_device *dev = interface_to_usbdev(intf);
	bool target = target_matches(dev), has_vendor = false;
	int configuration = dev->actconfig ? dev->actconfig->desc.bConfigurationValue : 0;
	unsigned int i;
	enum cx_config_action action;
	if (target && dev->config) {
		for (i = 0; i < dev->descriptor.bNumConfigurations; i++) {
			if (dev->config[i].desc.bConfigurationValue == 1 &&
			    dev->config[i].desc.bNumInterfaces == 1)
				has_vendor = true;
		}
	}
	action = cx_config_decide(correct && READ_ONCE(enabled), target,
				  configuration, has_vendor);
	if (action == CX_CONFIG_FORWARD) {
		atomic_inc(&forwarded);
		return stock_probe(intf, id);
	}
	if (action == CX_CONFIG_SELECT && atomic_inc_return(&attempts) <= 8) {
		int result = usb_driver_set_configuration(dev, 1);
		if (!result) {
			atomic_inc(&queued);
			pr_info("cx_usb_config_guard: queued configuration1 before stock bind (was %d)\n", configuration);
		} else {
			atomic_inc(&refused);
			pr_err("cx_usb_config_guard: configuration request failed=%d\n", result);
		}
	} else {
		atomic_inc(&refused);
	}
	/* The kernel-owned work item holds the device reference and reconfigures it
	 * after this callback returns. Never run old vendor I/O in the wrong mode. */
	return -ENODEV;
}

static bool dynamic_ids_empty(void)
{
	unsigned long flags;
	bool empty;
	spin_lock_irqsave(&stock->dynids.lock, flags);
	empty = list_empty(&stock->dynids.list);
	spin_unlock_irqrestore(&stock->dynids.lock, flags);
	return empty;
}

/* All registration transitions run under pm_mutex and without a device lock.
 * Core unregister removes the driver from the bus iterator, then synchronously
 * detaches under parent/interface locks. Drain probes before touching callbacks.
 * Never edit a callback in a registered driver, or free reachable module text. */
static int restore_locked(void)
{
	int result;
	WRITE_ONCE(enabled, false);
	if (!changed)
		return 0;
	if (stock->probe != guarded_probe && stock->probe != stock_probe)
		return last_error = -ESTALE;
	if (registered) {
		struct bus_type *bus = (void *)kallsyms_lookup_name("usb_bus_type");
		if (driver_find(stock->name, bus) != &stock->drvwrap.driver ||
		    !dynamic_ids_empty())
			return last_error = -EBUSY;
		usb_deregister(stock);
		registered = false;
		wait_for_device_probe();
	}
	stock->probe = stock_probe;
	result = usb_register_driver(stock, NULL, stock_module_name);
	registered = result == 0;
	if (!result) {
		wait_for_device_probe();
		WRITE_ONCE(changed, false);
	}
	last_error = result;
	pr_info("cx_usb_config_guard: restore=%d registered=%d queued=%d\n",
		result, registered, atomic_read(&queued));
	return result;
}

static int arm_locked(void)
{
	struct usb_driver *driver;
	struct usb_device *target;
	int result;
	if (pinned || changed)
		return -EBUSY;
	result = config_qualify(&driver, &target);
	if (result)
		return result;
	if (driver != stock || !target_matches(target))
		result = -ESTALE;
	usb_put_dev(target);
	if (result)
		return result;
	if (!try_module_get(THIS_MODULE))
		return -ENODEV;
	pinned = true;
	atomic_set(&attempts, 0); atomic_set(&queued, 0);
	atomic_set(&forwarded, 0); atomic_set(&refused, 0);
	WRITE_ONCE(changed, true);
	usb_deregister(stock);
	registered = false;
	wait_for_device_probe();
	stock->probe = guarded_probe;
	WRITE_ONCE(enabled, true);
	result = usb_register_driver(stock, NULL, stock_module_name);
	registered = result == 0;
	if (result) {
		last_error = result;
		restore_locked();
		return result; /* Pin stays until explicit cancel verifies restoration. */
	}
	wait_for_device_probe();
	deadline = jiffies + timeout_seconds * HZ;
	last_error = 0;
	pr_info("cx_usb_config_guard: armed correct=%d timeout=%u; stock power callbacks preserved\n",
		correct, timeout_seconds);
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
	if (!mutex_trylock(suspend_mutex))
		return -EBUSY;
	if (sysfs_streq(value, "arm")) {
		result = arm_locked();
	} else {
		result = restore_locked();
		if (!result && !changed && registered && pinned) {
			pinned = false;
			release_pin = true;
		}
	}
	mutex_unlock(suspend_mutex);
	if (release_pin)
		module_put(THIS_MODULE);
	return result;
}

static int status_get(char *buffer, const struct kernel_param *unused)
{
	(void)unused;
	return scnprintf(buffer, PAGE_SIZE,
		"ready=%d correct=%d enabled=%d changed=%d registered=%d pinned=%d attempts=%d queued=%d forwarded=%d refused=%d error=%d",
		READ_ONCE(ready), correct, READ_ONCE(enabled), READ_ONCE(changed),
		READ_ONCE(registered), READ_ONCE(pinned), atomic_read(&attempts),
		atomic_read(&queued), atomic_read(&forwarded), atomic_read(&refused),
		READ_ONCE(last_error));
}
static const struct kernel_param_ops control_ops = { .set = control_set };
static const struct kernel_param_ops status_ops = { .get = status_get };
module_param_cb(control, &control_ops, NULL, 0200);
module_param_cb(status, &status_ops, NULL, 0444);

static int expire(void *unused)
{
	(void)unused;
	while (!kthread_should_stop()) {
		msleep(250);
		if (READ_ONCE(enabled) && mutex_trylock(suspend_mutex)) {
			if (enabled && time_after_eq(jiffies, deadline))
				restore_locked();
			mutex_unlock(suspend_mutex);
		}
	}
	return 0;
}

static int __init guard_init(void)
{
	struct usb_device *target;
	int result;
	BUILD_BUG_ON(sizeof(struct kernel_param) != 40);
	BUILD_BUG_ON(offsetof(struct kernel_param, ops) != 16);
	BUILD_BUG_ON(offsetof(struct kernel_param_ops, set) != 8);
	BUILD_BUG_ON(offsetof(struct kernel_param_ops, get) != 16);
	if (timeout_seconds < 5 || timeout_seconds > 900)
		return -EINVAL;
	result = config_qualify(&stock, &target);
	if (result)
		return result;
	strlcpy(serial, target->serial, sizeof(serial));
	root_hub = usb_get_dev(target->parent);
	usb_put_dev(target);
	stock_probe = stock->probe;
	stock_module_name = stock->drvwrap.driver.mod_name;
	suspend_mutex = (void *)kallsyms_lookup_name("pm_mutex");
	expiry_task = kthread_run(expire, NULL, "cx-usb-cfg");
	if (IS_ERR(expiry_task)) {
		usb_put_dev(root_hub);
		return PTR_ERR(expiry_task);
	}
	WRITE_ONCE(ready, true);
	pr_info("cx_usb_config_guard: loaded inert; awaiting explicit arm\n");
	return 0;
}

static void __exit guard_exit(void)
{
	/* A changed callback or unverified registration holds our self-reference. */
	WRITE_ONCE(ready, false);
	kthread_stop(expiry_task);
	usb_put_dev(root_hub);
	pr_info("cx_usb_config_guard: unloaded with stock registration restored\n");
}
module_init(guard_init);
module_exit(guard_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Explicitly armed CX USB pre-bind configuration experiment");
