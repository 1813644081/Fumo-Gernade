cmake_minimum_required(VERSION 3.20)
project(ThrowablesNative LANGUAGES CXX)

if(NOT WIN32 OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "Use a 64-bit Windows toolchain to build the two helper DLLs.")
endif()
set(MESHOPT_SOURCE_DIR "" CACHE PATH "Root of a local meshoptimizer source tree")
if(NOT EXISTS "${MESHOPT_SOURCE_DIR}/src/meshoptimizer.h")
    message(FATAL_ERROR "Set MESHOPT_SOURCE_DIR to the meshoptimizer checkout. See README.md.")
endif()

set(MESHOPT_BUILD_SHARED_LIBS ON)
set(MESHOPT_INSTALL OFF)
set(MESHOPT_BUILD_DEMO OFF)
set(MESHOPT_BUILD_GLTFPACK OFF)
add_subdirectory("${MESHOPT_SOURCE_DIR}" meshoptimizer EXCLUDE_FROM_ALL)

add_library(sample_model SHARED author/shared/sample_model.cpp)
target_compile_features(sample_model PRIVATE cxx_std_17)
add_dependencies(sample_model meshoptimizer)
foreach(target sample_model meshoptimizer)
    set_target_properties(${target} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin/$<CONFIG>")
endforeach()
