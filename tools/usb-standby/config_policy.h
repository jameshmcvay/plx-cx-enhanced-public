// SPDX-License-Identifier: GPL-2.0-only
#ifndef CX_USB_CONFIG_POLICY_H
#define CX_USB_CONFIG_POLICY_H
enum cx_config_action { CX_CONFIG_FORWARD, CX_CONFIG_SELECT, CX_CONFIG_REFUSE };
static inline enum cx_config_action cx_config_decide(int enabled, int target,
						    int configuration, int has_vendor)
{
	if (!enabled || !target || configuration == 1)
		return CX_CONFIG_FORWARD;
	if (configuration < 1 || !has_vendor)
		return CX_CONFIG_REFUSE;
	return CX_CONFIG_SELECT;
}
#endif
