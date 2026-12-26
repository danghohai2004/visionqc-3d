cmake_minimum_required(VERSION 3.16)
project(visionqc_cpp VERSION 1.0.0 LANGUAGES C CXX)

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
target_compile_definitions(visionqc PRIVATE VISIONQC_VERSION="${PROJECT_VERSION}")

# Gói .deb: cmake --build cpp/build --target package. Tên các thư viện cần cài do dpkg tự tìm ra.
install(TARGETS visionqc RUNTIME DESTINATION bin)
install(FILES ../LICENSE DESTINATION share/doc/visionqc RENAME copyright)
set(CPACK_GENERATOR DEB)
set(CPACK_PACKAGE_NAME visionqc)
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "Finds defects on manufactured parts from 3D scans")
set(CPACK_PACKAGE_CONTACT "danghohai2004 <173996404+danghohai2004@users.noreply.github.com>")
set(CPACK_PACKAGING_INSTALL_PREFIX /usr)
set(CPACK_STRIP_FILES ON)
set(CPACK_DEBIAN_FILE_NAME DEB-DEFAULT)
set(CPACK_DEBIAN_PACKAGE_SHLIBDEPS ON)
set(CPACK_DEBIAN_PACKAGE_SECTION science)
include(CPack)

option(BUILD_TESTING "Biên dịch cả test (cần GoogleTest)" ON)
if(NOT BUILD_TESTING)
    return()
endif()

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
target_include_directories(visionqc_tests PRIVATE src)
target_link_libraries(visionqc_tests PRIVATE visionqc_core GTest::gtest_main)
gtest_discover_tests(visionqc_tests)
