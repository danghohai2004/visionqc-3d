cmake_minimum_required(VERSION 3.16)
project(visionqc_cpp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(visionqc
    src/main.cpp
    src/inspector.cpp
)

target_include_directories(visionqc PRIVATE include)
