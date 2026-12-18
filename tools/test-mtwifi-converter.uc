'use strict';

import { convert } from 'mtwifi.converter';
import { defs } from 'mtwifi.defaults';

function check(condition, message) {
    if (!condition)
        die("Converter regression: " + message + "\n");
}

function equal(actual, expected, message) {
    check(actual === expected, message + sprintf(" (expected %J, got %J)", expected, actual));
}

function radio(band, country, width, channel) {
    return convert({
        config: { band, country, htmode: width, channel },
        interfaces: {
            main: {
                mtwifi_ifname: band == "2g" ? "ra0" : "rax0",
                config: { mode: "ap", ssid: "converter-fixture", encryption: "psk2", key: "fixture-only" }
            }
        }
    });
}

function dfs(dat, region, auto) {
    equal(dat.RDRegion, region, "radar domain");
    equal(dat.IEEE80211H, "1", "802.11h enabled");
    equal(dat.DfsEnable, "1", "DFS enabled");
    equal(dat.DfsDedicatedZeroWait, auto ? "2" : "0", "dedicated zero-wait mode");
    equal(dat.DfsZeroWait, auto ? "1" : "0", "zero-wait enabled in AUTO");
    equal(dat.DfsZeroWaitCacTime, "255", "existing off-channel CAC value");
    equal(dat.DfsZeroWaitDefault, auto ? "1" : "0", "default zero-wait enabled in AUTO");
}

function merge_dat(profile, updates) {
    for (let key, value in updates)
        profile[key] = value;
}

for (let country, regions in defs.COUNTRY_REGIONS) {
    check(length(country) == 2 && length(regions) == 3, "country entry structure");
    check(type(regions[0]) == "int" && type(regions[1]) == "int", "numeric region indices");
    check(index(["CE", "FCC", "JAP"], regions[2]) >= 0, "known radar domain");
}
equal(join(",", defs.COUNTRY_REGIONS.SE), "1,1,CE", "SE schema mapping");

let se2 = radio("2g", "SE", "HE40", "auto");
equal(se2.CountryRegion, 1, "2.4 GHz region");
equal(se2.AutoChannelSelect, "3", "automatic channel selection");
equal(se2.Channel, "0", "automatic channel placeholder");
equal(se2.HT_BW, "1", "HE40 width");
equal(se2.HT_BSSCoexistence, "1", "2.4 GHz coexistence");
equal(se2.SSID1, "converter-fixture", "AP config retained");
let fixed2 = radio("2g", "SE", "HE40", "6");
equal(fixed2.Channel, "6", "2.4 GHz fixed channel retained");
equal(fixed2.AutoChannelSelect, "0", "2.4 GHz fixed channel selection");
for (let dat in [se2, fixed2])
    for (let field in ["RDRegion", "IEEE80211H", "DfsEnable", "DfsDedicatedZeroWait",
                       "DfsZeroWait", "DfsZeroWaitCacTime", "DfsZeroWaitDefault"])
        check(!exists(dat, field), "2.4 GHz must not emit " + field);

// Render both channel modes at both widths and apply each update over an
// existing DAT profile, as the live integration does.
for (let width in ["HE80", "HE160"]) {
    let auto = radio("5g", "SE", width, "auto");
    let profile = {};
    merge_dat(profile, auto);
    dfs(profile, "CE", true);
    equal(profile.AutoChannelSelect, "3", "5 GHz automatic channel selection");
    equal(profile.Channel, "0", "5 GHz automatic channel placeholder");
    equal(profile.VHT_BW, width == "HE80" ? "1" : "2", "automatic channel width");

    for (let channel in ["36", "100"]) {
        merge_dat(profile, radio("5g", "SE", width, channel));
        dfs(profile, "CE", false);
        equal(profile.AutoChannelSelect, "0", "fixed channel selection");
        equal(profile.Channel, channel, "fixed channel retained");
        equal(profile.VHT_BW, width == "HE80" ? "1" : "2", "fixed channel width");

        merge_dat(profile, auto);
        dfs(profile, "CE", true);
        equal(profile.AutoChannelSelect, "3", "automatic channel selection restored");
        equal(profile.Channel, "0", "fixed channel cleared");
    }
}

let se5 = radio("5g", "SE", "HE80", "auto");
dfs(se5, "CE", true);
equal(se5.CountryRegionABand, 1, "SE 5 GHz region");
equal(se5.VHT_BW, "1", "HE80 width");

let us = radio("5g", "US", "VHT80", "36");
dfs(us, "FCC", false);
equal(us.CountryRegionABand, 0, "US 5 GHz region");
equal(us.Channel, "36", "fixed channel retained");
equal(us.AutoChannelSelect, "0", "fixed channel selection");

let jp = radio("5g", "JP", "HE160", "auto");
dfs(jp, "JAP", true);
equal(jp.CountryRegionABand, 9, "JP 5 GHz region");
equal(jp.VHT_BW, "2", "HE160 width");

for (let country in [null, "", "S", "SWE"]) {
    let dat = radio("5g", country, "HE80", "auto");
    check(dat.CountryCode == null && dat.RDRegion == null && dat.DfsEnable == null,
        "missing/invalid-length country must not emit regulatory overrides");
}
let fallback = radio("5g", "ZZ", "HE80", "auto");
dfs(fallback, "FCC", true);
equal(fallback.CountryRegionABand, 13, "existing unknown-country fallback");

// Changing country replaces every emitted DFS/domain field during DAT merging.
merge_dat(se5, us);
dfs(se5, "FCC", false);
equal(se5.CountryCode, "US", "country transition");
merge_dat(se5, jp);
dfs(se5, "JAP", true);
equal(se5.CountryCode, "JP", "country transition back to AUTO");

// Exercise the converter's explicit clearing branch using a test-only schema
// entry; no actual country mapping or installed firmware is changed.
defs.COUNTRY_REGIONS.QX = [1, 1, ""];
let clear = radio("5g", "QX", "HE80", "auto");
merge_dat(se5, clear);
equal(se5.RDRegion, "", "old radar domain cleared");
for (let key in ["IEEE80211H", "DfsEnable", "DfsDedicatedZeroWait", "DfsZeroWait", "DfsZeroWaitDefault"])
    equal(se5[key], "0", "old DFS override cleared: " + key);

print("Patched converter tests passed for 2.4/5 GHz, CE/FCC/JAP, AUTO, manual 36/100, HE80/HE160, and transitions.\n");
