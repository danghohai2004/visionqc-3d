cmake_minimum_required(VERSION 3.16)
project(visionqc_cpp LANGUAGES C CXX)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Eigen3 REQUIRED)
find_package(OpenCV REQUIRED COMPONENTS core imgproc imgcodecs dnn)
find_package(PkgConfig REQUIRED)
pkg_check_modules(FLANN REQUIRED IMPORTED_TARGET flann)
find_package(OpenMP REQUIRED)

add_library(visionqc_core STATIC
    src/geometry.cpp
    src/inspector.cpp
    src/model.cpp
    src/surface.cpp
)
target_include_directories(visionqc_core PUBLIC include)
target_include_directories(visionqc_core SYSTEM PUBLIC ${OpenCV_INCLUDE_DIRS})
target_compile_options(visionqc_core PRIVATE -Wall -Wextra)
target_link_libraries(visionqc_core PUBLIC
    Eigen3::Eigen ${OpenCV_LIBS} PkgConfig::FLANN OpenMP::OpenMP_CXX
)

add_executable(visionqc src/main.cpp)
target_compile_options(visionqc PRIVATE -Wall -Wextra)
target_link_libraries(visionqc PRIVATE visionqc_core)

enable_testing()
find_package(GTest REQUIRED)
include(GoogleTest)
add_executable(visionqc_tests
    tests/test_geometry.cpp
    tests/test_inspector.cpp
    tests/test_model.cpp
    tests/test_surface.cpp
)
target_compile_definitions(visionqc_tests PRIVATE
    TEST_DATA_DIR="${CMAKE_CURRENT_SOURCE_DIR}/tests/data"
)
target_link_libraries(visionqc_tests PRIVATE visionqc_core GTest::gtest_main)
gtest_discover_tests(visionqc_tests)
