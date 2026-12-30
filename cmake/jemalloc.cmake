# Android arm64 only. Use the upstream declarations with the je_ prefix LWJGL expects.
set(source "${SOURCES}/jemalloc")
set(generated "${CMAKE_CURRENT_BINARY_DIR}/jemalloc/include")
if(NOT JEMALLOC_VERSION MATCHES "^([0-9]+)[.]([0-9]+)[.]([0-9]+)$")
    message(FATAL_ERROR "Expected a jemalloc release tag, got '${JEMALLOC_VERSION}'")
endif()
set(jemalloc_version_major "${CMAKE_MATCH_1}")
set(jemalloc_version_minor "${CMAKE_MATCH_2}")
set(jemalloc_version_bugfix "${CMAKE_MATCH_3}")
set(jemalloc_version_nrev 0)
set(jemalloc_version_gid "${JEMALLOC_COMMIT}")
set(jemalloc_version "${JEMALLOC_VERSION}-${jemalloc_version_nrev}-g${jemalloc_version_gid}")
set(je_ je_)
set(private_namespace je_)
set(install_suffix "")
# Translate the upstream Autoconf templates using the Android arm64 settings.
set(android_defines
    "LG_SIZEOF_PTR 3" "LG_SIZEOF_INT 2" "LG_SIZEOF_LONG 3"
    "LG_SIZEOF_LONG_LONG 3" "LG_SIZEOF_INTMAX_T 3"
    "LG_VADDR 48" "LG_PAGE 14" "LG_HUGEPAGE 21"
    "HAVE_CPU_SPINWAIT 1" [=[CPU_SPINWAIT __asm__ volatile("isb")]=]
    [=[JEMALLOC_PREFIX "je_"]=] [=[JEMALLOC_CPREFIX "JE_"]=]
    "JEMALLOC_PRIVATE_NAMESPACE je_" [=[JEMALLOC_CONFIG_MALLOC_CONF ""]=]
    "JEMALLOC_USABLE_SIZE_CONST const"
    JEMALLOC_CONFIG_ENV JEMALLOC_CONFIG_FILE JEMALLOC_OVERRIDE_MEMALIGN

    # Clang
    JEMALLOC_HAVE_ATTR JEMALLOC_HAVE_ATTR_ALLOC_SIZE JEMALLOC_HAVE_ATTR_FORMAT_ARG
    JEMALLOC_HAVE_ATTR_FORMAT_PRINTF JEMALLOC_HAVE_ATTR_FALLTHROUGH
    JEMALLOC_HAVE_ATTR_COLD JEMALLOC_HAVE_ATTR_DEPRECATED
    JEMALLOC_C11_ATOMICS JEMALLOC_HAVE_ASM_VOLATILE JEMALLOC_HAVE_INT128
    JEMALLOC_HAVE_BUILTIN_CLZ JEMALLOC_HAS_ALLOCA_H JEMALLOC_HAS_RESTRICT
    "JEMALLOC_INTERNAL_UNREACHABLE __builtin_unreachable"
    "JEMALLOC_INTERNAL_FFS __builtin_ffs" "JEMALLOC_INTERNAL_FFSL __builtin_ffsl"
    "JEMALLOC_INTERNAL_FFSLL __builtin_ffsll"
    "JEMALLOC_INTERNAL_POPCOUNT __builtin_popcount"
    "JEMALLOC_INTERNAL_POPCOUNTL __builtin_popcountl"

    # Bionic. Use pthread keys for a library loaded after JVM startup.
    JEMALLOC_STRERROR_R_RETURNS_CHAR_WITH_GNU_SOURCE
    JEMALLOC_TLS_MODEL JEMALLOC_THREADED_INIT JEMALLOC_HAVE_PTHREAD
    JEMALLOC_HAVE_PTHREAD_ATFORK JEMALLOC_HAVE_PTHREAD_SETNAME_NP
    JEMALLOC_HAVE_PTHREAD_GETNAME_NP JEMALLOC_HAVE_SCHED_GETCPU
    JEMALLOC_HAVE_SCHED_SETAFFINITY JEMALLOC_HAVE_DLSYM
    JEMALLOC_HAVE_CLOCK_MONOTONIC JEMALLOC_HAVE_CLOCK_MONOTONIC_COARSE
    JEMALLOC_HAVE_CLOCK_REALTIME JEMALLOC_HAVE_GETTID JEMALLOC_HAVE_PRCTL
    JEMALLOC_USE_SYSCALL JEMALLOC_READLINKAT
    JEMALLOC_PROC_SYS_VM_OVERCOMMIT_MEMORY JEMALLOC_MAPS_COALESCE
    JEMALLOC_HAVE_MPROTECT JEMALLOC_HAVE_MADVISE JEMALLOC_MADVISE_DONTDUMP
    JEMALLOC_PURGE_MADVISE_DONTNEED JEMALLOC_PURGE_MADVISE_DONTNEED_ZEROS
    JEMALLOC_RETAIN JEMALLOC_STATS JEMALLOC_FILL JEMALLOC_CACHE_OBLIVIOUS
    JEMALLOC_ZERO_REALLOC_DEFAULT_FREE)

function(jemalloc_template header output)
    set(template "${source}/include/jemalloc/${header}.h.in")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${template}")
    file(READ "${template}" content)
    foreach(definition IN LISTS android_defines)
        string(REGEX MATCH "^[A-Za-z0-9_]+" key "${definition}")
        string(REPLACE "#undef ${key}\n" "#define ${definition}\n" content "${content}")
    endforeach()
    string(REGEX REPLACE "#undef ([A-Za-z0-9_]+)" "/* #undef \\1 */" content "${content}")
    set(${output} "${content}" PARENT_SCOPE)
endfunction()

set(headers "${generated}/jemalloc")
jemalloc_template(internal/jemalloc_internal_defs internal_defs)
file(CONFIGURE OUTPUT "${headers}/internal/jemalloc_internal_defs.h" CONTENT "${internal_defs}" @ONLY)
configure_file("${source}/include/jemalloc/internal/jemalloc_preamble.h.in"
               "${headers}/internal/jemalloc_preamble.h" @ONLY)

# Assemble the C implementation header as in jemalloc.sh. The public API
# already uses je_, so no consumer-side renaming or demangling is needed.
jemalloc_template(jemalloc_defs public_defs)
set(public_header "#ifndef JEMALLOC_H_\n#define JEMALLOC_H_\n#pragma GCC system_header\n${public_defs}\n")
foreach(header jemalloc_macros jemalloc_protos jemalloc_typedefs)
    jemalloc_template(${header} fragment)
    string(APPEND public_header "${fragment}\n")
endforeach()
string(APPEND public_header "#endif /* JEMALLOC_H_ */\n")
file(CONFIGURE OUTPUT "${headers}/jemalloc.h" CONTENT "${public_header}" @ONLY)

# zone.c implements Apple's malloc zones. Hide internal symbols instead of
# building a second set of objects to discover and rename them with nm.
file(GLOB sources CONFIGURE_DEPENDS "${source}/src/*.c")
list(REMOVE_ITEM sources "${source}/src/zone.c")
add_library(jemalloc SHARED ${sources})
set_target_properties(jemalloc PROPERTIES C_VISIBILITY_PRESET hidden)
# 5.3.1 uses this builtin in bit_util.h but omits its slot from the template.
target_compile_definitions(jemalloc PRIVATE _GNU_SOURCE JEMALLOC_NO_PRIVATE_NAMESPACE
    JEMALLOC_INTERNAL_POPCOUNTLL=__builtin_popcountll)
target_include_directories(jemalloc PRIVATE
    "${generated}"
    "${source}/include")
target_link_libraries(jemalloc PRIVATE m dl)
set(native_target jemalloc)
