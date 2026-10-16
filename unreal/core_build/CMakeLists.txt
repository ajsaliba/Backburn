# Standalone build of the Unreal plugin's simulation core (no Unreal Engine needed).
#
# Builds the SAME C++ files that the WildfireCore plugin compiles inside Unreal:
#   wf_core_server  headless simulator speaking the bridge protocol over stdin/stdout
#                   (used by src/ue_bridge and by tests/test_ue_core.py)
#   wf_core_tests   C++ self-tests (Rothermel vs Anderson 1982, JSON, sanity checks)
#
# Flags emulate Unreal's defaults: no exceptions, no RTTI, shadowing is an error.
#   cmake -S unreal/core_build -B unreal/core_build/build -G Ninja -DCMAKE_BUILD_TYPE=Release
#   cmake --build unreal/core_build/build
# (or simply: uv run python scripts/build_ue_core.py)
cmake_minimum_required(VERSION 3.20)
project(wildfire_core CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(CORE_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core)
file(GLOB CORE_SOURCES CONFIGURE_DEPENDS ${CORE_DIR}/*.cpp)

if(MSVC)
  set(WF_FLAGS /W4 /WX /GR- /EHs-c- /D_HAS_EXCEPTIONS=0 /permissive-)
else()
  set(WF_FLAGS -Wall -Wextra -Wshadow -Werror -fno-exceptions -fno-rtti)
endif()

add_library(wf_core STATIC ${CORE_SOURCES})
target_include_directories(wf_core PUBLIC ${CORE_DIR})
target_compile_options(wf_core PRIVATE ${WF_FLAGS})

add_executable(wf_core_server server/main.cpp)
target_link_libraries(wf_core_server PRIVATE wf_core)
target_compile_options(wf_core_server PRIVATE ${WF_FLAGS})

add_executable(wf_core_tests tests/core_tests.cpp)
target_link_libraries(wf_core_tests PRIVATE wf_core)
target_compile_options(wf_core_tests PRIVATE ${WF_FLAGS})

if(MINGW)
  # Self-contained .exe: no libstdc++/libgcc DLLs needed next to it.
  target_link_options(wf_core_server PRIVATE -static)
  target_link_options(wf_core_tests PRIVATE -static)
endif()
