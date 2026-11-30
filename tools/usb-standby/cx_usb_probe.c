// SPDX-License-Identifier: GPL-2.0-only
/* Inert CX ABI probe. No GPIO writes, patching, PM hooks, or persistent state. */
#include "cx_usb_abi.h"

static int __init cx_probe_init(void)
{
	struct device *dev;
	struct lg1k_usbphy *phy;
	int result = cx_qualify(&dev, &phy);
	if (!result) {
		put_device(dev);
		pr_info("cx_usb_probe: PASS live code, module ABI and PHY identity; no mutation\n");
	}
	return result;
}

static void __exit cx_probe_exit(void)
{
	pr_info("cx_usb_probe: unloaded; no GPIO or power policy changes\n");
}

module_init(cx_probe_init);
module_exit(cx_probe_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Read-only ABI qualification for the CX USB standby investigation");
