// SPDX-License-Identifier: GPL-2.0-only
/* Read-only ABI/scope qualification. Never changes driver registration. */
#include "cx_usb_config_abi.h"

static int __init config_probe_init(void)
{
	struct usb_driver *driver;
	struct usb_device *target;
	int result = config_qualify(&driver, &target);
	if (result) {
		pr_err("cx_usb_config_probe: REFUSED qualification=%d\n", result);
		return result;
	}
	pr_info("cx_usb_config_probe: PASS live code and USB ABI; single target on port4-1, configuration1, one bound interface, no dynamic IDs; registration unchanged\n");
	usb_put_dev(target);
	return 0;
}

static void __exit config_probe_exit(void)
{
	pr_info("cx_usb_config_probe: unloaded; no driver changes\n");
}
module_init(config_probe_init);
module_exit(config_probe_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Read-only CX USB configuration guard qualification");
