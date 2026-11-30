/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdio.h>
#include "policy.h"

int main(void)
{
	unsigned int word = 0;
	unsigned long site = 0xffffffc00051e824UL;
	int armed, normal, match, id, gpio, oc, request, hits = 0;
	for (armed = 0; armed <= 1; armed++)
	for (normal = 0; normal <= 1; normal++)
	for (match = 0; match <= 1; match++)
	for (id = -1; id <= 4; id++)
	for (gpio = 89; gpio <= 91; gpio++)
	for (oc = 90; oc <= 92; oc++)
	for (request = -1; request <= 2; request++)
		hits += cx_keep_vbus(armed, normal, match, id, gpio, oc, request);
	assert(hits == 1);
	assert(cx_keep_vbus(1, 1, 1, 2, 90, 91, 0));
	assert(cx_encode_bl(site, 0xffffffc00051e360UL, &word));
	assert(word == 0x97fffecf);
	assert(cx_encode_bl(site, site - (1UL << 27), &word));
	assert(word == 0x96000000);
	assert(cx_encode_bl(site, site + (1UL << 27) - 4, &word));
	assert(word == 0x95ffffff);
	word = 0xdeadbeef;
	assert(!cx_encode_bl(site, site - (1UL << 27) - 4, &word));
	assert(!cx_encode_bl(site, site + (1UL << 27), &word));
	assert(!cx_encode_bl(site + 1, site, &word));
	assert(!cx_encode_bl(site, site + 2, &word));
	assert(word == 0xdeadbeef);
	/* A matching register alone must not suppress another device's write. */
	assert(cx_keep_adapter_power(1, 1, 1, 1, 0x26, 2, 2, 1, 0x30));
	assert(cx_keep_adapter_power(1, 1, 1, 1, 0x33, 1, 1, 1, 0));
	assert(!cx_keep_adapter_power(0, 1, 1, 1, 0x26, 2, 2, 1, 0x30));
	assert(!cx_keep_adapter_power(1, 0, 1, 1, 0x26, 2, 2, 1, 0x30));
	assert(!cx_keep_adapter_power(1, 1, 0, 1, 0x26, 2, 2, 1, 0x30));
	assert(!cx_keep_adapter_power(1, 1, 1, 2, 0x26, 2, 2, 1, 0x30));
	assert(!cx_keep_adapter_power(1, 1, 1, 1, 0x26, 1, 2, 1, 0x30));
	assert(!cx_keep_adapter_power(1, 1, 1, 1, 0x26, 2, 1, 1, 0x30));
	assert(!cx_keep_adapter_power(1, 1, 1, 1, 0x26, 2, 2, 0, 0x30));
	assert(!cx_keep_adapter_power(1, 1, 1, 1, 0x26, 2, 2, 1, 0x10));
	assert(!cx_keep_adapter_power(1, 1, 1, 1, 0x33, 1, 1, 1, 1));
	/* RX shutdown, reset and unrelated commands must retain stock behavior. */
	for (request = 0; request < 256; request++)
		if (request != 0x26 && request != 0x33)
			assert(!cx_keep_adapter_power(1, 1, 1, 1, request, 2, 2, 1, 0x30));
	puts("PASS: 1728 scope combinations and signed branch boundaries");
	puts("PASS: adapter power scope excludes RX shutdown and unrelated requests");
	return 0;
}
