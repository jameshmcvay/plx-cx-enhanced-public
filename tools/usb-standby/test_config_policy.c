// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include "config_policy.h"
int main(void)
{
	assert(cx_config_decide(1, 1, 2, 1) == CX_CONFIG_SELECT);
	assert(cx_config_decide(1, 1, 1, 1) == CX_CONFIG_FORWARD);
	assert(cx_config_decide(0, 1, 2, 1) == CX_CONFIG_FORWARD);
	assert(cx_config_decide(1, 0, 2, 1) == CX_CONFIG_FORWARD);
	assert(cx_config_decide(1, 0, 0, 0) == CX_CONFIG_FORWARD);
	assert(cx_config_decide(1, 1, 2, 0) == CX_CONFIG_REFUSE);
	assert(cx_config_decide(1, 1, 0, 1) == CX_CONFIG_REFUSE);
	assert(cx_config_decide(1, 1, -1, 1) == CX_CONFIG_REFUSE);
	puts("PASS: 8 configuration scope/refusal cases");
	return 0;
}
