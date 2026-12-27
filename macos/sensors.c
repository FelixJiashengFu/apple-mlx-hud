// Optional Apple silicon sensors. No shell commands, polling subprocess or elevated privileges.
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <stdint.h>

double hud_gpu_usage(void) {
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault,
                                                       IOServiceMatching("AGXAccelerator"));
    if (!service) return -1;
    CFTypeRef stats = IORegistryEntryCreateCFProperty(service, CFSTR("PerformanceStatistics"), NULL, 0);
    IOObjectRelease(service);
    double value = -1;
    if (stats && CFGetTypeID(stats) == CFDictionaryGetTypeID()) {
        CFNumberRef field = CFDictionaryGetValue(stats, CFSTR("Device Utilization %"));
        if (field && CFGetTypeID(field) == CFNumberGetTypeID())
            CFNumberGetValue(field, kCFNumberDoubleType, &value);
    }
    if (stats) CFRelease(stats);
    return value >= 0 && value <= 100 ? value : -1;
}

// IOReport is optional and undocumented. If missing, unusable or unitless, do not guess.
#define WEAK __attribute__((weak_import))
extern CFDictionaryRef IOReportCopyChannelsInGroup(CFStringRef, CFStringRef, uint64_t, uint64_t, uint64_t) WEAK;
extern CFTypeRef IOReportCreateSubscription(void *, CFMutableDictionaryRef, CFMutableDictionaryRef *, uint64_t, void *) WEAK;
extern CFDictionaryRef IOReportCreateSamples(CFTypeRef, CFMutableDictionaryRef, void *) WEAK;
extern CFStringRef IOReportChannelGetChannelName(CFDictionaryRef) WEAK;
extern CFStringRef IOReportChannelGetUnitLabel(CFDictionaryRef) WEAK;
extern int64_t IOReportSimpleGetIntegerValue(CFDictionaryRef, int32_t) WEAK;

static double joule_scale(CFStringRef unit) {
    if (!unit) return 0;
    if (CFEqual(unit, CFSTR("nJ"))) return 1e-9;
    if (CFEqual(unit, CFSTR("uJ")) || CFEqual(unit, CFSTR("µJ"))) return 1e-6;
    if (CFEqual(unit, CFSTR("mJ"))) return 1e-3;
    if (CFEqual(unit, CFSTR("J"))) return 1;
    return 0;
}

// One per process. Only the owning thread calls this function.
double hud_gpu_energy(void) {
    static CFTypeRef subscription;
    static CFMutableDictionaryRef channels;
    static int initialized;
    if (!initialized) {
        initialized = 1;
        if (!IOReportCopyChannelsInGroup || !IOReportCreateSubscription || !IOReportCreateSamples ||
            !IOReportChannelGetChannelName || !IOReportChannelGetUnitLabel || !IOReportSimpleGetIntegerValue)
            return -1;
        CFDictionaryRef request = IOReportCopyChannelsInGroup(CFSTR("Energy Model"), NULL, 0, 0, 0);
        if (!request) return -1;
        channels = CFDictionaryCreateMutableCopy(NULL, 0, request);
        CFRelease(request);
        if (channels) {
            CFMutableDictionaryRef subscribed = NULL;
            subscription = IOReportCreateSubscription(NULL, channels, &subscribed, 0, NULL);
            if (subscribed) CFRelease(subscribed);
        }
    }
    if (!subscription) return -1;
    CFDictionaryRef snapshot = IOReportCreateSamples(subscription, channels, NULL);
    if (!snapshot) return -1;
    CFArrayRef items = CFDictionaryGetValue(snapshot, CFSTR("IOReportChannels"));
    double total = 0;
    int valid = 0;
    if (items && CFGetTypeID(items) == CFArrayGetTypeID()) {
        for (CFIndex i = 0; i < CFArrayGetCount(items); i++) {
            CFDictionaryRef item = CFArrayGetValueAtIndex(items, i);
            CFStringRef name = IOReportChannelGetChannelName(item);
            if (!name || !(CFEqual(name, CFSTR("GPU Energy")) || CFStringHasSuffix(name, CFSTR("_GPU Energy")))) continue;
            double scale = joule_scale(IOReportChannelGetUnitLabel(item));
            int64_t value = IOReportSimpleGetIntegerValue(item, 0);
            if (!scale || value < 0) { valid = 0; break; }
            valid = 1;
            total += scale * value;
        }
    }
    CFRelease(snapshot);
    return valid ? total : -1;
}
