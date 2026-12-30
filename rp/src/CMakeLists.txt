# Set minimum required version of CMake
cmake_minimum_required(VERSION 3.26)

set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

find_package(Perl)
if(NOT PERL_FOUND)
    message(FATAL_ERROR "Perl is needed for generating the fsdata.c file")
endif()

# if PICOTOOL_OVERRIDE_DIR system environment variable is set,
# then use that as the folder for the picotool executable
if (DEFINED ENV{PICOTOOL_OVERRIDE_DIR})
    message("PICOTOOL_OVERRIDE_DIR env var is set to '$ENV{PICOTOOL_OVERRIDE_DIR}'")
    add_executable(picotool IMPORTED GLOBAL)
    set_property(TARGET picotool PROPERTY IMPORTED_LOCATION $ENV{PICOTOOL_OVERRIDE_DIR}/picotool)
    # check the picotool version:
    execute_process(COMMAND $ENV{PICOTOOL_OVERRIDE_DIR}/picotool version
                    OUTPUT_VARIABLE PICOTOOL_VERSION
                    OUTPUT_STRIP_TRAILING_WHITESPACE)
    string(REGEX MATCH "^picotool v${picotool_VERSION_REQUIRED}" PICOTOOL_VERSION_MATCH ${PICOTOOL_VERSION})
    if (NOT PICOTOOL_VERSION_MATCH)
        message("picotool version response was: ${PICOTOOL_VERSION}")
        message(FATAL_ERROR "PICOTOOL_OVERRIDE_DIR is set to '$ENV{PICOTOOL_OVERRIDE_DIR}', but the version of picotool found is not ${picotool_VERSION_REQUIRED}")
    else()
        message("picotool version response was: ${PICOTOOL_VERSION}")
    endif()
endif ()

# If not specified, use pico_w as default board type
set(BOARD_TYPE $ENV{BOARD_TYPE})
if(NOT BOARD_TYPE)
    set(BOARD_TYPE "pico_w")
endif()
set(PICO_BOARD ${BOARD_TYPE})

# Determine board type macros
if("${BOARD_TYPE}" STREQUAL "pico_w")
    add_compile_definitions(BOARD_TYPE_PICO_W=1 BOARD_TYPE_PICO=0 BOARD_TYPE_CUSTOM16MB=0)
elseif("${BOARD_TYPE}" STREQUAL "pico")
    add_compile_definitions(BOARD_TYPE_PICO_W=0 BOARD_TYPE_PICO=1 BOARD_TYPE_CUSTOM16MB=0)
elseif("${BOARD_TYPE}" STREQUAL "sidecartos_16mb")
    add_compile_definitions(BOARD_TYPE_PICO_W=0 BOARD_TYPE_PICO=1 BOARD_TYPE_CUSTOM16MB=0)
else()
    message(FATAL_ERROR "Unknown BOARD_TYPE: ${BOARD_TYPE}")
endif()

# Add the env variable FATFS_SDK_PATH if it does not exist
if(NOT DEFINED ENV{FATFS_SDK_PATH})
    set(ENV{FATFS_SDK_PATH} ../../fatfs-sdk)
endif()
# Show the value
message("FATFS_SDK_PATH: $ENV{FATFS_SDK_PATH}")

# Add the env variable PICO_SDK_PATH if it does not exist
if(NOT DEFINED ENV{PICO_SDK_PATH})
    set(ENV{PICO_SDK_PATH} ../../pico-sdk)
endif()
# Show the value
message("PICO_SDK_PATH: $ENV{PICO_SDK_PATH}")

# Add the env variable PICO_EXTRAS_PATH if it does not exist
if(NOT DEFINED ENV{PICO_EXTRAS_PATH})
    set(ENV{PICO_EXTRAS_PATH} ../../pico-extras)
endif()
# Show the value
message("PICO_EXTRAS_PATH: $ENV{PICO_EXTRAS_PATH}")

# Include build functions from Pico SDK
include($ENV{PICO_SDK_PATH}/pico_sdk_init.cmake)
include($ENV{PICO_EXTRAS_PATH}/external/pico_extras_import.cmake)

# Set name of project (as PROJECT_NAME) and C/C   standards
project(rp C CXX)
set(CMAKE_C_STANDARD 11)
# Creates a pico-sdk subdirectory in our project for the libraries
pico_sdk_init()

# Create the fsdata.c file
set(MAKE_FS_DATA_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/external/makefsdata)
set(GENERATE_FS_DATA_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/external/generate_fsdata.pl)
set(FSDATA_WORK_DIR ${CMAKE_CURRENT_BINARY_DIR}/fsdata_work)
set(FLASH_USAGE_REPORT_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/report_flash_usage.cmake)
set(RP_SIZE_TOOL ${CMAKE_SIZE_UTIL})
file(GLOB_RECURSE RP_FS_FILES LIST_DIRECTORIES false
        ${CMAKE_CURRENT_LIST_DIR}/fs/*)
if (NOT RP_SIZE_TOOL)
    find_program(RP_SIZE_TOOL NAMES arm-none-eabi-size)
endif()

# WARNING: I use a modified version of the makefsdata script to add text/css headers, not supported in the original tool
if (NOT EXISTS ${MAKE_FS_DATA_SCRIPT})
        file(DOWNLOAD
                https://raw.githubusercontent.com/sidecartridge/lwip/c476c83fd7fda8befd4fb3f99bac99cb2f31e9fd/src/apps/http/makefsdata/makefsdata
                ${MAKE_FS_DATA_SCRIPT}
                )
endif()

add_custom_command(
        OUTPUT ${CMAKE_CURRENT_LIST_DIR}/fsdata_srv.c
        COMMAND
                ${PERL_EXECUTABLE} ${GENERATE_FS_DATA_SCRIPT}
                ${MAKE_FS_DATA_SCRIPT}
                ${CMAKE_CURRENT_LIST_DIR}/fs
                ${CMAKE_CURRENT_LIST_DIR}/fsdata_srv.c
                ${FSDATA_WORK_DIR}
        DEPENDS
                ${GENERATE_FS_DATA_SCRIPT}
                ${MAKE_FS_DATA_SCRIPT}
                ${RP_FS_FILES}
        WORKING_DIRECTORY ${CMAKE_CURRENT_LIST_DIR}
        COMMENT "Minifying web assets and generating fsdata_srv.c"
        VERBATIM
)
add_custom_target(generate_rp_fsdata DEPENDS ${CMAKE_CURRENT_LIST_DIR}/fsdata_srv.c)

# Compile TLS support into the download client. The scheme is selected at
# runtime per URL: https:// negotiates TLS, http:// stays plain.
# MUST be defined before any add_subdirectory: the flag changes struct
# layouts (httpc request, lwIP altcp fields) and every target that
# compiles lwIP or httpc.h has to agree on it, or the linked binary mixes
# incompatible layouts (hard fault on the first download).
add_definitions(-DFMANAGER_DOWNLOAD_HTTPS=1)

add_subdirectory(settings)

# Add u8g2 library
add_subdirectory(u8g2)

# Add qrcodegen library
add_subdirectory(qrcodegen)

# Add miniz library (ZIP extraction)
add_subdirectory(miniz)

# Add HTTP client library
add_subdirectory(httpc)
add_dependencies(httpc generate_rp_fsdata)

# Tell CMake where to find other source code
add_subdirectory($ENV{FATFS_SDK_PATH}/src build)
  
# Tell CMake where to find the executable source file
add_executable(${PROJECT_NAME} 
        main.c
)
add_dependencies(${PROJECT_NAME} generate_rp_fsdata)

pico_generate_pio_header(${PROJECT_NAME} ${CMAKE_CURRENT_LIST_DIR}/romemul.pio)

target_sources(${PROJECT_NAME} PRIVATE
        aconfig.c
        blink.c
        cardguard.c
        copy.c
        display.c
        display_term.c
        display_mngr.c
        download.c
        gconfig.c
        hw_config.c
        mbedtls_config.h
        mbedtls_ms_time.c
        mngr.c
        mngr_httpd.c
        network.c
        reset.c
        romemul.c
        sdcard.c
        select.c
        floppy.c
        stfs.c
        stx.c
        unzip.c
        usb_descriptors.c
        usb_mass.c
        tusb_config.h
        settings/settings.c)

# Create map/bin/hex/uf2 files
pico_add_extra_outputs(${PROJECT_NAME})

if (RP_SIZE_TOOL)
    add_custom_command(
            TARGET ${PROJECT_NAME} POST_BUILD
            COMMAND
                    ${CMAKE_COMMAND}
                    -DREPORT_ELF=$<TARGET_FILE:${PROJECT_NAME}>
                    -DLINKER_SCRIPT=${CMAKE_CURRENT_LIST_DIR}/memmap_rp.ld
                    -DSIZE_TOOL=${RP_SIZE_TOOL}
                    -DREPORT_NAME=RP
                    -P ${FLASH_USAGE_REPORT_SCRIPT}
            VERBATIM
    )
else()
    message(WARNING "arm-none-eabi-size not found. RP flash usage report disabled.")
endif()

# Link libraries required for the project
target_link_libraries(${PROJECT_NAME} PRIVATE
    ${LINK_LIBRARIES}        # External or additional libraries passed as variables
    hardware_flash           # Flash memory access
    no-OS-FatFS-SD-SDIO-SPI-RPi-Pico                # FATFS library   
    pico_lwip                # lwIP library
    pico_lwip_http           # lwIP httpd library
    pico_lwip_mbedtls        # lwIP mbedTLS library
    pico_lwip_mdns          # lwIP mDNS library
    pico_mbedtls             # mbedTLS library
    pico_multicore           # Multicore support
    pico_stdlib              # Core functionality
    httpc                    # HTTP client
    miniz                    # ZIP extraction library
    qrcodegen                # QR code generation library
    settings                 # Custom settings library
    tinyusb_device           # USB mount
    u8g2                     # for display
)

# Conditionally link the CYW43 architecture library if supported
if (PICO_CYW43_SUPPORTED)
    target_link_libraries(${PROJECT_NAME} PRIVATE
        pico_cyw43_arch_lwip_poll
#        pico_cyw43_arch_lwip_threadsafe_background
        )
else()
    message(WARNING "CYW43 architecture not supported")
endif()

# 🔑  Make sure our config directory is FIRST on the search list
target_include_directories(${PROJECT_NAME} BEFORE PRIVATE 
        ${CMAKE_CURRENT_SOURCE_DIR}/ff
)

# Link custom memmap with reserved memory for ROMs
set_target_properties(${PROJECT_NAME} PROPERTIES
        PICO_TARGET_LINKER_SCRIPT ${CMAKE_CURRENT_LIST_DIR}/memmap_rp.ld
)

# Needed to include lwipopts.h properly
target_include_directories(${PROJECT_NAME} PRIVATE 
    ${CMAKE_CURRENT_LIST_DIR}
    ${CMAKE_CURRENT_LIST_DIR}/include
    ${CMAKE_CURRENT_LIST_DIR}/..)


# Use reduced space for ROMs
pico_set_binary_type(${PROJECT_NAME} rp)

# Fetch the values from the environment variables
set(RELEASE_TYPE $ENV{RELEASE_TYPE})
set(RELEASE_VERSION $ENV{RELEASE_VERSION})
set(RELEASE_DATE $ENV{RELEASE_DATE})
set(_DEBUG $ENV{DEBUG_MODE})

# If the environment variables are not set, use default values
if(NOT RELEASE_VERSION)

    # Check if RELEASE_TYPE is set and not empty, otherwise use default "FINAL"
    if(NOT RELEASE_TYPE OR RELEASE_TYPE STREQUAL "")
        set(RELEASE_TYPE "final")
    endif()

    # Determine the file name based on RELEASE_TYPE
    if(RELEASE_TYPE STREQUAL "final")
        set(VERSION_FILE_NAME "version.txt")
    else()
        set(VERSION_FILE_NAME "version-${RELEASE_TYPE}.txt")
    endif()
    
    # Remove newline character if present
    string(STRIP "${RELEASE_VERSION}" RELEASE_VERSION)

    # In case version.txt is empty or does not exist, use a default version
    if("${RELEASE_VERSION}" STREQUAL "")
        set(RELEASE_VERSION "v0.0.1dev")
    endif()
endif()

if(NOT RELEASE_DATE)
        string(TIMESTAMP CURRENT_DATE_TIME "%Y-%m-%d %H:%M:%S")
        set(RELEASE_DATE ${CURRENT_DATE_TIME})
endif()

if (NOT _DEBUG)
        set(_DEBUG 0)
endif()

# Debug outputs
pico_enable_stdio_usb(${PROJECT_NAME} 0)
# Workaround to disable USB output in release builds
if(${_DEBUG} STREQUAL "0")
    pico_enable_stdio_uart(${PROJECT_NAME} 0)
else()
    pico_enable_stdio_uart(${PROJECT_NAME} 1)
endif()

# Print the variables on screen
message("RELEASE_TYPE: " ${RELEASE_TYPE})
message("RELEASE_VERSION: " ${RELEASE_VERSION})
message("RELEASE_DATE: " ${RELEASE_DATE})
message("DEBUG_MODE: " ${_DEBUG})
message("LATEST_RELEASE_URL: " ${LATEST_RELEASE_URL})

# Pass these values to the C compiler
add_definitions(-DRELEASE_TYPE="${RELEASE_TYPE}")
add_definitions(-DRELEASE_VERSION="${RELEASE_VERSION}")
add_definitions(-DRELEASE_DATE="${RELEASE_DATE}")
add_definitions(-DLATEST_RELEASE_URL="${LATEST_RELEASE_URL}")

# Pass the APP_UUID_KEY to the C compiler
if(DEFINED ENV{APP_UUID_KEY} AND NOT "$ENV{APP_UUID_KEY}" STREQUAL "")
    message(STATUS "Using APP_UUID_KEY from environment: $ENV{APP_UUID_KEY}")
    add_definitions(-DCURRENT_APP_UUID_KEY=\"$ENV{APP_UUID_KEY}\")
else()
    message(STATUS "Using default UUID")
    add_definitions(-DCURRENT_APP_UUID_KEY=\"44444444-4444-4444-8444-444444444444\")
endif()

# Pass the _DEBUG flag to the C compiler
add_definitions(-D_DEBUG=${_DEBUG})

# The vendored fatfs-sdk ships development asserts (myASSERT) that are noreturn.
# With no microSD card the SPI probe leaves the RX FIFO non-empty and trips
# chk_spi() in my_spi.c, halting startup until a power-cycle (the "app won't start
# without a card" bug). Build with NDEBUG so those dev asserts compile out and a
# missing card fails gracefully (SD init returns an error and the app shows a
# "no card" screen). The app itself uses no runtime asserts, and DPRINTF logging
# is gated on _DEBUG (not NDEBUG), so debug builds still log.
target_compile_definitions(${PROJECT_NAME} PRIVATE NDEBUG)

# lwIP's memory-pressure recovery is predicated on malloc being allowed to fail.
# tcp_alloc() reclaims TIME-WAIT/LAST-ACK/CLOSING pcbs, and pbuf_alloc() drops the
# packet so TCP retransmits, ONLY when the allocation returns NULL. Since lwipopts.h
# sets MEMP_MEM_MALLOC=1 those allocations route to malloc, and pico_malloc's default
# PICO_MALLOC_PANIC=1 panics instead of returning NULL — so none of that recovery can
# ever run and the first moment of pressure halts the board ("Out of memory" panic
# after ~1.95MB of chunked upload). Let allocation fail so the stack can degrade and
# recover instead. The heap/stack boundary stays enforced: _sbrk() itself refuses to
# grow past __StackLimit and returns failure.
target_compile_definitions(${PROJECT_NAME} PRIVATE PICO_MALLOC_PANIC=0)

# Device/Computer type
add_definitions(-DDISPLAY_ATARIST)

# We don't modify the flash in Core 1
add_definitions(-DPICO_FLASH_ASSUME_CORE0_SAFE=1)

# (FMANAGER_DOWNLOAD_HTTPS is defined near the top of this file: it must
# exist BEFORE add_subdirectory(httpc) so every target compiles lwIP and
# the request structs with the same layout.)

# Remove unused data
target_link_options(${PROJECT_NAME} PRIVATE
   "-Wl,--gc-sections"
   "-Wl,--strip-all"
)

# Enable clang-tidy (you need to have clang-tidy installed on your system)
find_program(CLANG_TIDY_EXE NAMES clang-tidy)

if(CLANG_TIDY_EXE)
    set(CMAKE_C_CLANG_TIDY "${CLANG_TIDY_EXE}")
    message(STATUS "Found clang-tidy: ${CLANG_TIDY_EXE}")
else()
    message(WARNING "clang-tidy not found, skipping linting")
endif()

# Find clang-format executable
find_program(CLANG_FORMAT_BIN NAMES clang-format)

if(CLANG_FORMAT_BIN)
    message(STATUS "Found clang-format: ${CLANG_FORMAT_BIN}")
    message(STATUS "Linting in the source dir: ${CMAKE_SOURCE_DIR}")

    # Add a custom target to run clang-format on all source files
    file(GLOB_RECURSE ALL_CXX_SOURCE_FILES
        "${CMAKE_SOURCE_DIR}/*.c"
        "${CMAKE_SOURCE_DIR}/include/*.h"
    )

    add_custom_target(clang-format
        COMMAND ${CLANG_FORMAT_BIN}
        -i
        -style=file
        ${ALL_CXX_SOURCE_FILES}
        WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}/../..
        COMMENT "Running clang-format on the source code..."
        VERBATIM
    )

else()
    message(WARNING "clang-format not found!")
endif()
