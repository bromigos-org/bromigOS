// The fallback lock screen's config on the real parser: hyprlang, with every option,
// category and handler hyprlock registers, so a key, a value or a block hyprlock would
// refuse is refused here too. Built and run by tests/test_hyprlock_config.py:
//
//     g++ -std=c++23 hyprlock_check.cpp $(pkg-config --cflags --libs hyprlang) -o hyprlock-check
//     hyprlock-check path/to/hyprlock.conf
//
// It prints "<category> <count>" for each widget category, then exits 0; or prints
// hyprlang's errors and exits 1.
//
// The registrations, the layout and gradient values, the source, bezier and animation
// handlers and configStringToInt are hyprlock 0.9.7's (src/config/ConfigManager.cpp,
// src/helpers/MiscFunctions.cpp, src/core/AnimationManager.cpp), trimmed to what checks a
// config: nothing is drawn. hyprlock is BSD-3-Clause:
//
//   Copyright (c) 2024, Hypr Development
//   Redistribution and use in source and binary forms, with or without modification, are
//   permitted provided that the following conditions are met: (1) redistributions of source
//   code must retain the above copyright notice, this list of conditions and the following
//   disclaimer; (2) redistributions in binary form must reproduce the above copyright notice,
//   this list of conditions and the following disclaimer in the documentation and/or other
//   materials provided with the distribution; (3) neither the name of the copyright holder nor
//   the names of its contributors may be used to endorse or promote products derived from this
//   software without specific prior written permission. THIS SOFTWARE IS PROVIDED BY THE
//   COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES ARE
//   DISCLAIMED.

#include <hyprlang.hpp>

#include <algorithm>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <format>
#include <glob.h>
#include <iostream>
#include <set>
#include <string>
#include <vector>

static std::string                 g_currentPath;
static Hyprlang::CConfig*          g_config = nullptr;
static std::set<std::string>       g_beziers   = {"default", "linear"};
static const std::set<std::string> ANIMATIONS = {"global",           "fade",           "inputField",      "inputFieldColors", "inputFieldFade",
                                                 "inputFieldWidth",  "inputFieldDots", "fadeIn",          "fadeOut"};

static std::string                 trim(const std::string& in) {
    const auto first = in.find_first_not_of(" \t");
    if (first == std::string::npos)
        return "";
    const auto last = in.find_last_not_of(" \t");
    return in.substr(first, last - first + 1);
}

// hyprutils' CVarList(args) with its defaults: split on ',', each part trimmed; past the end is "".
static std::vector<std::string> varList(const std::string& in) {
    std::vector<std::string> out;
    std::string              rest = in;
    while (true) {
        const auto pos = rest.find(',');
        out.push_back(trim(rest.substr(0, pos)));
        if (pos == std::string::npos)
            break;
        rest = rest.substr(pos + 1);
    }
    out.resize(std::max<size_t>(out.size(), 8));
    return out;
}

// hyprutils' isNumber.
static bool isNumber(const std::string& str, bool allowfloat) {
    std::string copy = str;
    if (copy.starts_with('-'))
        copy = copy.substr(1);
    if (copy.empty())
        return false;
    bool point = !allowfloat;
    for (auto& c : copy) {
        if (c == '.') {
            if (point)
                return false;
            point = true;
            continue;
        }
        if (!std::isdigit(c))
            return false;
    }
    if (copy.starts_with('.') || copy.ends_with('.'))
        return false;
    return true;
}

static int64_t configStringToInt(const std::string& VALUE) {
    auto parseHex = [](const std::string& value) -> int64_t {
        try {
            size_t position;
            auto   result = stoll(value, &position, 16);
            if (position == value.size())
                return result;
        } catch (const std::exception&) {}
        throw std::invalid_argument("invalid hex " + value);
    };
    if (VALUE.starts_with("0x"))
        return parseHex(VALUE);
    if (VALUE.starts_with("rgba(") && VALUE.ends_with(')')) {
        const auto V = trim(VALUE.substr(5, VALUE.length() - 6));
        if (std::count(V.begin(), V.end(), ',') == 3) {
            std::string rolling = V;
            auto        r       = configStringToInt(trim(rolling.substr(0, rolling.find(','))));
            rolling             = rolling.substr(rolling.find(',') + 1);
            auto g              = configStringToInt(trim(rolling.substr(0, rolling.find(','))));
            rolling             = rolling.substr(rolling.find(',') + 1);
            auto b              = configStringToInt(trim(rolling.substr(0, rolling.find(','))));
            rolling             = rolling.substr(rolling.find(',') + 1);
            uint8_t a           = 0;
            try {
                a = std::round(std::stof(trim(rolling.substr(0, rolling.find(',')))) * 255.f);
            } catch (std::exception&) { throw std::invalid_argument("failed parsing " + V); }
            return (a * (int64_t)0x1000000) + (r * (int64_t)0x10000) + (g * (int64_t)0x100) + b;
        } else if (V.length() == 8) {
            const auto RGBA = parseHex(V);
            return (RGBA >> 8) + (0x1000000 * (RGBA & 0xFF));
        }
        throw std::invalid_argument("rgba() expects length of 8 characters (4 bytes) or 4 comma separated values");
    }
    if (VALUE.starts_with("rgb(") && VALUE.ends_with(')')) {
        const auto V = trim(VALUE.substr(4, VALUE.length() - 5));
        if (std::count(V.begin(), V.end(), ',') == 2) {
            std::string rolling = V;
            auto        r       = configStringToInt(trim(rolling.substr(0, rolling.find(','))));
            rolling             = rolling.substr(rolling.find(',') + 1);
            auto g              = configStringToInt(trim(rolling.substr(0, rolling.find(','))));
            rolling             = rolling.substr(rolling.find(',') + 1);
            auto b              = configStringToInt(trim(rolling.substr(0, rolling.find(','))));
            return (int64_t)0xFF000000 + (r * (int64_t)0x10000) + (g * (int64_t)0x100) + b;
        } else if (V.length() == 6) {
            return parseHex(V) + 0xFF000000;
        }
        throw std::invalid_argument("rgb() expects length of 6 characters (3 bytes) or 3 comma separated values");
    }
    if (VALUE.starts_with("true") || VALUE.starts_with("on") || VALUE.starts_with("yes"))
        return 1;
    if (VALUE.starts_with("false") || VALUE.starts_with("off") || VALUE.starts_with("no"))
        return 0;
    if (VALUE.empty() || !isNumber(VALUE, false))
        throw std::invalid_argument("cannot parse \"" + VALUE + "\" as an int.");
    try {
        return std::stoll(VALUE);
    } catch (std::exception& e) { throw std::invalid_argument(std::string{"stoll threw: "} + e.what()); }
}

static Hyprlang::CParseResult failed(const std::string& why) {
    Hyprlang::CParseResult result;
    if (!why.empty())
        result.setError(why.c_str());
    return result;
}

// The custom values keep nothing: a marker, so the destructor has something to free.
static void keep(void** data) {
    if (!*data)
        *data = new int{0};
}

static void forget(void** data) {
    delete reinterpret_cast<int*>(*data);
    *data = nullptr;
}

static Hyprlang::CParseResult layoutValue(const char* v, void** data) {
    keep(data);
    const std::string VALUE = v;
    const auto        SPLIT = VALUE.find(',');
    if (SPLIT == std::string::npos)
        return failed(std::format("expected two comma seperated values, got {}", VALUE));
    auto lhs = VALUE.substr(0, SPLIT);
    auto rhs = VALUE.substr(SPLIT + 1);
    if (rhs.starts_with(" "))
        rhs = rhs.substr(1);
    if (lhs.contains(",") || rhs.contains(","))
        return failed(std::format("too many arguments in {}", VALUE));
    if (lhs.ends_with("%"))
        lhs.pop_back();
    if (rhs.ends_with("%"))
        rhs.pop_back();
    try {
        (void)std::stof(lhs);
        (void)std::stof(rhs);
    } catch (const std::exception&) { return failed(std::format("invalid layout values: {}", VALUE)); }
    return failed("");
}

static Hyprlang::CParseResult gradientValue(const char* VALUE, void** data) {
    keep(data);
    const std::string V          = VALUE;
    size_t            colours    = 0;
    std::string       parseError = "";
    std::string       rolling    = V;
    while (!rolling.empty()) {
        const auto  SPACEPOS = rolling.find(' ');
        const bool  LAST     = SPACEPOS == std::string::npos;
        std::string var      = rolling.substr(0, SPACEPOS);
        if (var.find("rgb") != std::string::npos) {
            const auto CLOSEPARENPOS = rolling.find(')');
            if (CLOSEPARENPOS == std::string::npos || CLOSEPARENPOS + 1 >= rolling.length()) {
                var = trim(rolling);
                rolling.clear();
            } else {
                var     = rolling.substr(0, CLOSEPARENPOS + 1);
                rolling = trim(rolling.substr(CLOSEPARENPOS + 2));
            }
        } else if (var.find("deg") != std::string::npos) {
            try {
                (void)std::stoi(var.substr(0, var.find("deg")));
            } catch (...) { parseError = "Error parsing gradient " + V; }
            break;
        } else
            rolling = trim(rolling.substr(LAST ? rolling.length() : SPACEPOS + 1));
        if (colours >= 10) {
            parseError = "Error parsing gradient " + V + ": max colors is 10.";
            break;
        }
        if (var.empty())
            continue;
        try {
            (void)configStringToInt(var);
            colours++;
        } catch (std::exception& e) { parseError = "Error parsing gradient " + V + ": " + e.what(); }
    }
    if (V.empty())
        colours++;
    if (colours == 0)
        parseError = "Error parsing gradient " + V + ": No colors?";
    return failed(parseError);
}

static std::string absolutePath(const std::string& rawpath, const std::string& currentDir) {
    std::filesystem::path path = rawpath;
    if (rawpath.starts_with("~/") && getenv("HOME"))
        path = std::string(getenv("HOME")) + rawpath.substr(1);
    if (path.is_relative())
        path = std::filesystem::path(currentDir) / path;
    return std::filesystem::weakly_canonical(path).string();
}

static Hyprlang::CParseResult handleSource(const char*, const char* v) {
    const std::string rawpath = v;
    if (rawpath.length() < 2)
        return failed("source path " + rawpath + " bogus!");
    glob_t g;
    memset(&g, 0, sizeof(glob_t));
    const auto CURRENTDIR = std::filesystem::path(g_currentPath).parent_path().string();
    if (auto r = glob(absolutePath(rawpath, CURRENTDIR).c_str(), GLOB_TILDE, nullptr, &g); r != 0) {
        globfree(&g);
        return failed(std::format("source= globbing error: {}", r == GLOB_NOMATCH ? "found no match" : "read error"));
    }
    std::vector<std::string> paths(g.gl_pathv, g.gl_pathv + g.gl_pathc);
    globfree(&g);
    for (auto& raw : paths) {
        const auto PATH = absolutePath(raw, CURRENTDIR);
        if (PATH.empty() || PATH == g_currentPath)
            continue;
        if (!std::filesystem::is_regular_file(PATH)) {
            if (std::filesystem::exists(PATH))
                continue;
            return failed("source file " + PATH + " doesn't exist!");
        }
        auto backup   = g_currentPath;
        g_currentPath = PATH;
        g_config->parseFile(PATH.c_str());
        g_currentPath = backup;
    }
    return failed("");
}

static Hyprlang::CParseResult handleBezier(const char*, const char* v) {
    const auto ARGS = varList(v);
    for (int i = 1; i <= 4; i++)
        if (ARGS[i] == "")
            return failed("too few arguments");
    try {
        for (int i = 1; i <= 4; i++)
            (void)std::stof(ARGS[i]);
    } catch (const std::exception&) { return failed("invalid bezier arguments"); }
    if (ARGS[5] != "")
        return failed("too many arguments");
    g_beziers.insert(ARGS[0]);
    return failed("");
}

static Hyprlang::CParseResult handleAnimation(const char*, const char* v) {
    const auto ARGS = varList(v);
    if (!ANIMATIONS.contains(ARGS[0]))
        return failed("no such animation");
    int64_t enabled = 0;
    try {
        enabled = configStringToInt(ARGS[1]);
    } catch (std::exception& e) { return failed(e.what()); }
    if (enabled > 1 || enabled < 0)
        return failed("invalid animation on/off state");
    if (!enabled)
        return failed("");
    if (!isNumber(ARGS[2], true) || std::stof(ARGS[2]) <= 0)
        return failed("invalid speed");
    if (!g_beziers.contains(ARGS[3]))
        return failed("no such bezier");
    return failed("");
}

static Hyprlang::CUSTOMTYPE GRADIENTCONFIG(const char* def) {
    return Hyprlang::CUSTOMTYPE{&gradientValue, &forget, def};
}

static Hyprlang::CUSTOMTYPE LAYOUTCONFIG(const char* def) {
    return Hyprlang::CUSTOMTYPE{&layoutValue, &forget, def};
}

static const std::vector<std::string> WIDGETS = {"background", "shape", "image", "input-field", "label"};

int                                   main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: hyprlock-check CONFIG\n";
        return 2;
    }
    g_currentPath = std::filesystem::absolute(argv[1]).string();
    Hyprlang::CConfig config(g_currentPath.c_str(), Hyprlang::SConfigOptions{.throwAllErrors = true, .allowMissingConfig = false});
    g_config = &config;

#define SHADOWABLE(name)                                                                                                                                                           \
    config.addSpecialConfigValue(name, "shadow_size", Hyprlang::INT{3});                                                                                                           \
    config.addSpecialConfigValue(name, "shadow_passes", Hyprlang::INT{0});                                                                                                         \
    config.addSpecialConfigValue(name, "shadow_color", Hyprlang::INT{0xFF000000});                                                                                                 \
    config.addSpecialConfigValue(name, "shadow_boost", Hyprlang::FLOAT{1.2});
#define CLICKABLE(name) config.addSpecialConfigValue(name, "onclick", Hyprlang::STRING{""});

    config.addConfigValue("general:text_trim", Hyprlang::INT{1});
    config.addConfigValue("general:hide_cursor", Hyprlang::INT{0});
    config.addConfigValue("general:ignore_empty_input", Hyprlang::INT{0});
    config.addConfigValue("general:immediate_render", Hyprlang::INT{0});
    config.addConfigValue("general:fractional_scaling", Hyprlang::INT{2});
    config.addConfigValue("general:screencopy_mode", Hyprlang::INT{0});
    config.addConfigValue("general:fail_timeout", Hyprlang::INT{2000});
    config.addConfigValue("general:disable_screencopy", Hyprlang::INT{0});

    config.addConfigValue("auth:pam:enabled", Hyprlang::INT{1});
    config.addConfigValue("auth:pam:module", Hyprlang::STRING{"hyprlock"});
    config.addConfigValue("auth:fingerprint:enabled", Hyprlang::INT{0});
    config.addConfigValue("auth:fingerprint:ready_message", Hyprlang::STRING{"(Scan fingerprint to unlock)"});
    config.addConfigValue("auth:fingerprint:present_message", Hyprlang::STRING{"Scanning fingerprint"});
    config.addConfigValue("auth:fingerprint:retry_delay", Hyprlang::INT{250});

    config.addConfigValue("animations:enabled", Hyprlang::INT{1});

    config.addSpecialCategory("background", Hyprlang::SSpecialCategoryOptions{.key = nullptr, .anonymousKeyBased = true});
    config.addSpecialConfigValue("background", "monitor", Hyprlang::STRING{""});
    config.addSpecialConfigValue("background", "path", Hyprlang::STRING{""});
    config.addSpecialConfigValue("background", "color", Hyprlang::INT{0xFF111111});
    config.addSpecialConfigValue("background", "blur_size", Hyprlang::INT{8});
    config.addSpecialConfigValue("background", "blur_passes", Hyprlang::INT{0});
    config.addSpecialConfigValue("background", "noise", Hyprlang::FLOAT{0.0117});
    config.addSpecialConfigValue("background", "contrast", Hyprlang::FLOAT{0.8917});
    config.addSpecialConfigValue("background", "brightness", Hyprlang::FLOAT{0.8172});
    config.addSpecialConfigValue("background", "vibrancy", Hyprlang::FLOAT{0.1686});
    config.addSpecialConfigValue("background", "vibrancy_darkness", Hyprlang::FLOAT{0.05});
    config.addSpecialConfigValue("background", "zindex", Hyprlang::INT{-1});
    config.addSpecialConfigValue("background", "reload_time", Hyprlang::INT{-1});
    config.addSpecialConfigValue("background", "reload_cmd", Hyprlang::STRING{""});
    config.addSpecialConfigValue("background", "crossfade_time", Hyprlang::FLOAT{-1.0});

    config.addSpecialCategory("shape", Hyprlang::SSpecialCategoryOptions{.key = nullptr, .anonymousKeyBased = true});
    config.addSpecialConfigValue("shape", "monitor", Hyprlang::STRING{""});
    config.addSpecialConfigValue("shape", "size", LAYOUTCONFIG("100,100"));
    config.addSpecialConfigValue("shape", "rounding", Hyprlang::INT{0});
    config.addSpecialConfigValue("shape", "border_size", Hyprlang::INT{0});
    config.addSpecialConfigValue("shape", "border_color", GRADIENTCONFIG("0xFF00CFE6"));
    config.addSpecialConfigValue("shape", "color", Hyprlang::INT{0xFF111111});
    config.addSpecialConfigValue("shape", "position", LAYOUTCONFIG("0,0"));
    config.addSpecialConfigValue("shape", "halign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("shape", "valign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("shape", "rotate", Hyprlang::FLOAT{0});
    config.addSpecialConfigValue("shape", "xray", Hyprlang::INT{0});
    config.addSpecialConfigValue("shape", "zindex", Hyprlang::INT{0});
    SHADOWABLE("shape");
    CLICKABLE("shape");

    config.addSpecialCategory("image", Hyprlang::SSpecialCategoryOptions{.key = nullptr, .anonymousKeyBased = true});
    config.addSpecialConfigValue("image", "monitor", Hyprlang::STRING{""});
    config.addSpecialConfigValue("image", "path", Hyprlang::STRING{""});
    config.addSpecialConfigValue("image", "size", Hyprlang::INT{150});
    config.addSpecialConfigValue("image", "rounding", Hyprlang::INT{-1});
    config.addSpecialConfigValue("image", "border_size", Hyprlang::INT{4});
    config.addSpecialConfigValue("image", "border_color", GRADIENTCONFIG("0xFFDDDDDD"));
    config.addSpecialConfigValue("image", "position", LAYOUTCONFIG("0,0"));
    config.addSpecialConfigValue("image", "halign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("image", "valign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("image", "rotate", Hyprlang::FLOAT{0});
    config.addSpecialConfigValue("image", "reload_time", Hyprlang::INT{-1});
    config.addSpecialConfigValue("image", "reload_cmd", Hyprlang::STRING{""});
    config.addSpecialConfigValue("image", "zindex", Hyprlang::INT{0});
    SHADOWABLE("image");
    CLICKABLE("image");

    config.addSpecialCategory("input-field", Hyprlang::SSpecialCategoryOptions{.key = nullptr, .anonymousKeyBased = true});
    config.addSpecialConfigValue("input-field", "monitor", Hyprlang::STRING{""});
    config.addSpecialConfigValue("input-field", "size", LAYOUTCONFIG("400,90"));
    config.addSpecialConfigValue("input-field", "inner_color", Hyprlang::INT{0xFFDDDDDD});
    config.addSpecialConfigValue("input-field", "outer_color", GRADIENTCONFIG("0xFF111111"));
    config.addSpecialConfigValue("input-field", "outline_thickness", Hyprlang::INT{4});
    config.addSpecialConfigValue("input-field", "dots_size", Hyprlang::FLOAT{0.25});
    config.addSpecialConfigValue("input-field", "dots_center", Hyprlang::INT{1});
    config.addSpecialConfigValue("input-field", "dots_spacing", Hyprlang::FLOAT{0.2});
    config.addSpecialConfigValue("input-field", "dots_rounding", Hyprlang::INT{-1});
    config.addSpecialConfigValue("input-field", "dots_text_format", Hyprlang::STRING{""});
    config.addSpecialConfigValue("input-field", "fade_on_empty", Hyprlang::INT{1});
    config.addSpecialConfigValue("input-field", "fade_timeout", Hyprlang::INT{2000});
    config.addSpecialConfigValue("input-field", "font_color", Hyprlang::INT{0xFF000000});
    config.addSpecialConfigValue("input-field", "font_family", Hyprlang::STRING{"Sans"});
    config.addSpecialConfigValue("input-field", "halign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("input-field", "valign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("input-field", "position", LAYOUTCONFIG("0,0"));
    config.addSpecialConfigValue("input-field", "placeholder_text", Hyprlang::STRING{"<i>Input Password</i>"});
    config.addSpecialConfigValue("input-field", "hide_input", Hyprlang::INT{0});
    config.addSpecialConfigValue("input-field", "hide_input_base_color", Hyprlang::INT{0xEE00FF99});
    config.addSpecialConfigValue("input-field", "rounding", Hyprlang::INT{-1});
    config.addSpecialConfigValue("input-field", "check_color", GRADIENTCONFIG("0xFF22CC88"));
    config.addSpecialConfigValue("input-field", "fail_color", GRADIENTCONFIG("0xFFCC2222"));
    config.addSpecialConfigValue("input-field", "fail_text", Hyprlang::STRING{"<i>$FAIL</i>"});
    config.addSpecialConfigValue("input-field", "check_text", Hyprlang::STRING{""});
    config.addSpecialConfigValue("input-field", "capslock_color", GRADIENTCONFIG(""));
    config.addSpecialConfigValue("input-field", "numlock_color", GRADIENTCONFIG(""));
    config.addSpecialConfigValue("input-field", "bothlock_color", GRADIENTCONFIG(""));
    config.addSpecialConfigValue("input-field", "invert_numlock", Hyprlang::INT{0});
    config.addSpecialConfigValue("input-field", "swap_font_color", Hyprlang::INT{0});
    config.addSpecialConfigValue("input-field", "zindex", Hyprlang::INT{0});
    SHADOWABLE("input-field");

    config.addSpecialCategory("label", Hyprlang::SSpecialCategoryOptions{.key = nullptr, .anonymousKeyBased = true});
    config.addSpecialConfigValue("label", "monitor", Hyprlang::STRING{""});
    config.addSpecialConfigValue("label", "position", LAYOUTCONFIG("0,0"));
    config.addSpecialConfigValue("label", "color", Hyprlang::INT{0xFFFFFFFF});
    config.addSpecialConfigValue("label", "font_size", Hyprlang::INT{16});
    config.addSpecialConfigValue("label", "text", Hyprlang::STRING{"Sample Text"});
    config.addSpecialConfigValue("label", "font_family", Hyprlang::STRING{"Sans"});
    config.addSpecialConfigValue("label", "halign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("label", "valign", Hyprlang::STRING{"center"});
    config.addSpecialConfigValue("label", "rotate", Hyprlang::FLOAT{0});
    config.addSpecialConfigValue("label", "text_align", Hyprlang::STRING{""});
    config.addSpecialConfigValue("label", "zindex", Hyprlang::INT{0});
    SHADOWABLE("label");
    CLICKABLE("label");

    config.registerHandler(&handleSource, "source", {.allowFlags = false});
    config.registerHandler(&handleBezier, "bezier", {.allowFlags = false});
    config.registerHandler(&handleAnimation, "animation", {.allowFlags = false});

    config.commence();
    const auto result = config.parse();
    if (result.error) {
        std::cout << result.getError() << "\n";
        return 1;
    }
    for (auto& w : WIDGETS)
        std::cout << w << " " << config.listKeysForSpecialCategory(w.c_str()).size() << "\n";
    return 0;
}
