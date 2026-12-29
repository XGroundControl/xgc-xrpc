# xgc_xrpc, C++17 (GNU 7.5 and newer, clang 10 and newer).
#
# XGC_XRPC_COMPONENTS selects the shared libraries to build. A component pulls
# in the ones it links against, and only the dependencies of the selected
# components are searched for:
#
#   unix       POSIX only                  diagnostics  C++ standard library only
#   bootstrap  OpenSSL (Crypto)            http         Boost >= 1.70 (Asio, Beast), OpenSSL
#   json_http  nlohmann_json >= 3.7        grpc         gRPC++ >= 1.16, Protobuf, pkg-config
#   udp        OpenSSL (Crypto) only, nothing else of this SDK (GNU 7.5 is enough)
#
# `-DXGC_XRPC_COMPONENTS=udp` builds and installs the udp.v1 library alone.
# grpc is not built by default because it needs the gRPC development packages.
#
# The xgc::xrpc C++ symbols use ABI generation 2 for UDP and 3 elsewhere.
# Header-only code (method.hpp, method_udp.hpp, method_http.hpp, stop.hpp,
# delivery.hpp) has no ABI and rides with the component that installs it.
set(XGC_XRPC_COMPONENTS "unix;diagnostics;bootstrap;http;json_http;udp" CACHE STRING
  "Components to build: unix diagnostics bootstrap http json_http grpc udp")
set(_xrpc_known unix diagnostics bootstrap http json_http grpc udp)
set(_xrpc_components ${XGC_XRPC_COMPONENTS})
foreach(_xrpc_name IN LISTS _xrpc_components)
  if(NOT _xrpc_name IN_LIST _xrpc_known)
    message(FATAL_ERROR "Unknown XGC_XRPC_COMPONENTS entry '${_xrpc_name}'; known: ${_xrpc_known}")
  endif()
endforeach()
if("json_http" IN_LIST _xrpc_components)
  list(APPEND _xrpc_components http)
endif()
if("http" IN_LIST _xrpc_components)
  list(APPEND _xrpc_components unix diagnostics bootstrap)
endif()
if("grpc" IN_LIST _xrpc_components)
  list(APPEND _xrpc_components unix diagnostics bootstrap)
endif()
if("bootstrap" IN_LIST _xrpc_components)
  list(APPEND _xrpc_components unix)
endif()
list(REMOVE_DUPLICATES _xrpc_components)
if(NOT _xrpc_components)
  message(FATAL_ERROR "XGC_XRPC_COMPONENTS selects nothing")
endif()
message(STATUS "xgc_xrpc components: ${_xrpc_components}")

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
include(CMakePackageConfigHelpers)

find_package(Threads REQUIRED)
if("bootstrap" IN_LIST _xrpc_components OR "udp" IN_LIST _xrpc_components)
  find_package(OpenSSL 1.1.1 REQUIRED COMPONENTS Crypto)
endif()
# Only http uses Boost; the bootstrap and diagnostics tests read JSON fixtures with it.
if("http" IN_LIST _xrpc_components OR (BUILD_TESTING AND
    ("bootstrap" IN_LIST _xrpc_components OR "diagnostics" IN_LIST _xrpc_components)))
  find_package(Boost 1.70 REQUIRED)
endif()
if("json_http" IN_LIST _xrpc_components)
  find_package(nlohmann_json 3.7 CONFIG REQUIRED)
endif()
if("grpc" IN_LIST _xrpc_components)
  find_package(Protobuf REQUIRED)
  find_package(PkgConfig REQUIRED)
  pkg_check_modules(xgc_xrpcNativeGrpc REQUIRED IMPORTED_TARGET grpc++>=1.16 grpc>=1.16)
endif()

# One shared library per component: target xgc_xrpc_<component>, alias
# xgc_xrpc::<component>, export file xgc_xrpc<Export>Targets.cmake. Everything a
# component installs carries its name as the install COMPONENT, which is how the
# packaging splits one build into Debian packages.
function(xgc_xrpc_component component export_name)
  cmake_parse_arguments(ARG "" "SOVERSION" "SOURCES;HEADERS" ${ARGN})
  if(NOT ARG_SOVERSION)
    message(FATAL_ERROR "xgc_xrpc_component(${component}) needs a SOVERSION")
  endif()
  set(target xgc_xrpc_${component})
  add_library(${target} SHARED ${ARG_SOURCES})
  add_library(xgc_xrpc::${component} ALIAS ${target})
  set_target_properties(${target} PROPERTIES EXPORT_NAME ${component}
    VERSION ${PROJECT_VERSION} SOVERSION ${ARG_SOVERSION} INSTALL_RPATH "$ORIGIN")
  target_compile_features(${target} PUBLIC cxx_std_17)
  target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic)
  target_include_directories(${target} PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
    $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)
  install(TARGETS ${target} EXPORT xgc_xrpc${export_name}Targets
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR} COMPONENT ${component}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR} COMPONENT ${component}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR} COMPONENT ${component})
  install(EXPORT xgc_xrpc${export_name}Targets NAMESPACE xgc_xrpc::
    DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/xgc_xrpc COMPONENT ${component})
  set(headers "")
  foreach(header IN LISTS ARG_HEADERS)
    list(APPEND headers include/xgc/xrpc/${header})
  endforeach()
  install(FILES ${headers} DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}/xgc/xrpc COMPONENT ${component})
endfunction()

# stop.hpp and delivery.hpp are header-only vocabulary of the unix base.
if("unix" IN_LIST _xrpc_components)
  xgc_xrpc_component(unix Unix SOVERSION 3 SOURCES src/unix.cpp HEADERS unix.hpp stop.hpp delivery.hpp)
endif()
if("diagnostics" IN_LIST _xrpc_components)
  xgc_xrpc_component(diagnostics Diagnostics SOVERSION 3 SOURCES src/diagnostics.cpp HEADERS diagnostics.hpp)
endif()
if("bootstrap" IN_LIST _xrpc_components)
  xgc_xrpc_component(bootstrap Bootstrap SOVERSION 3 SOURCES src/bootstrap.cpp HEADERS bootstrap.hpp)
  target_link_libraries(xgc_xrpc_bootstrap PUBLIC xgc_xrpc_unix PRIVATE OpenSSL::Crypto Threads::Threads)
endif()
if("http" IN_LIST _xrpc_components)
  set(_xrpc_http_headers http.hpp http_events.hpp bounded_output.hpp method_http.hpp)
  # The shared header-only router and describe_json have no transport dependency.
  # UDP owns method.hpp in combined installs and in the normal Debian packages.
  if(NOT "udp" IN_LIST _xrpc_components)
    list(APPEND _xrpc_http_headers method.hpp)
  endif()
  xgc_xrpc_component(http Http SOVERSION 3 SOURCES src/http.cpp src/http_events.cpp HEADERS ${_xrpc_http_headers})
  target_include_directories(xgc_xrpc_http SYSTEM PRIVATE ${Boost_INCLUDE_DIRS})
  target_compile_definitions(xgc_xrpc_http PRIVATE BOOST_ERROR_CODE_HEADER_ONLY)
  target_link_libraries(xgc_xrpc_http PUBLIC xgc_xrpc_unix xgc_xrpc_diagnostics
    xgc_xrpc_bootstrap PRIVATE Threads::Threads)
endif()
if("json_http" IN_LIST _xrpc_components)
  xgc_xrpc_component(json_http JsonHttp SOVERSION 3 SOURCES src/json_http.cpp HEADERS json_http.hpp)
  target_link_libraries(xgc_xrpc_json_http PUBLIC xgc_xrpc_http nlohmann_json::nlohmann_json)
endif()
if("grpc" IN_LIST _xrpc_components)
  xgc_xrpc_component(grpc Grpc SOVERSION 3 SOURCES src/grpc.cpp HEADERS grpc.hpp)
  target_link_libraries(xgc_xrpc_grpc PUBLIC xgc_xrpc_unix xgc_xrpc_diagnostics
    xgc_xrpc_bootstrap PkgConfig::xgc_xrpcNativeGrpc Threads::Threads)
endif()
if("udp" IN_LIST _xrpc_components)
  # method.hpp (the router, standard library only) and method_udp.hpp (the router on a
  # udp.v1 server) are header-only and travel with the library that every
  # distribution, Bionic included, ships.
  xgc_xrpc_component(udp Udp SOVERSION 2 SOURCES src/udp_wire.cpp src/udp_keys.cpp src/udp_net.cpp
    src/udp_server.cpp src/udp_client.cpp HEADERS udp.hpp method.hpp method_udp.hpp)
  target_link_libraries(xgc_xrpc_udp PRIVATE OpenSSL::Crypto Threads::Threads)
endif()

configure_package_config_file(cmake/xgc_xrpcConfig.cmake.in
  ${CMAKE_CURRENT_BINARY_DIR}/xgc_xrpcConfig.cmake
  INSTALL_DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/xgc_xrpc)
write_basic_package_version_file(${CMAKE_CURRENT_BINARY_DIR}/xgc_xrpcConfigVersion.cmake
  VERSION ${PROJECT_VERSION} COMPATIBILITY SameMajorVersion)
install(FILES ${CMAKE_CURRENT_BINARY_DIR}/xgc_xrpcConfig.cmake
  ${CMAKE_CURRENT_BINARY_DIR}/xgc_xrpcConfigVersion.cmake
  DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/xgc_xrpc COMPONENT config)

if(BUILD_TESTING)
  set(_xrpc_test_flags -Wall -Wextra -Wpedantic -UNDEBUG)
  # xgc_xrpc_test(<name> <source> LINK <libraries>...): one executable and one
  # ctest of the same name (xrpc_cpp_<name>), 30 s limit unless TIMEOUT is given.
  function(xgc_xrpc_test name source)
    cmake_parse_arguments(ARG "" "TIMEOUT" "LINK;SOURCES;ARGS" ${ARGN})
    add_executable(xrpc_cpp_${name}_test ${source} ${ARG_SOURCES})
    target_compile_features(xrpc_cpp_${name}_test PRIVATE cxx_std_17)
    target_compile_options(xrpc_cpp_${name}_test PRIVATE ${_xrpc_test_flags})
    target_link_libraries(xrpc_cpp_${name}_test PRIVATE ${ARG_LINK} Threads::Threads)
    add_test(NAME xrpc_cpp_${name} COMMAND xrpc_cpp_${name}_test ${ARG_ARGS})
    set_tests_properties(xrpc_cpp_${name} PROPERTIES TIMEOUT 30)
  endfunction()
  function(xgc_xrpc_boost_json_test name)
    target_include_directories(xrpc_cpp_${name}_test SYSTEM PRIVATE ${Boost_INCLUDE_DIRS})
    target_compile_definitions(xrpc_cpp_${name}_test PRIVATE BOOST_ERROR_CODE_HEADER_ONLY)
  endfunction()

  if("unix" IN_LIST _xrpc_components)
    xgc_xrpc_test(stop tests/stop_test.cpp LINK xgc_xrpc::unix)
  endif()
  if("diagnostics" IN_LIST _xrpc_components)
    xgc_xrpc_test(diagnostics tests/diagnostics_test.cpp LINK xgc_xrpc::diagnostics)
    xgc_xrpc_boost_json_test(diagnostics)
  endif()
  if("bootstrap" IN_LIST _xrpc_components)
    xgc_xrpc_test(bootstrap tests/bootstrap_test.cpp LINK xgc_xrpc::bootstrap OpenSSL::Crypto)
    xgc_xrpc_boost_json_test(bootstrap)
    target_compile_definitions(xrpc_cpp_bootstrap_test PRIVATE
      XRPC_BOOTSTRAP_FIXTURE="${CMAKE_CURRENT_SOURCE_DIR}/../contracts/fixtures/bootstrap.json")
  endif()
  if("http" IN_LIST _xrpc_components)
    foreach(case runtime http_host http_events resources fault diagnostic_transport)
      xgc_xrpc_test(${case} tests/${case}_test.cpp LINK xgc_xrpc::http)
    endforeach()
    xgc_xrpc_test(method_http tests/method_http_test.cpp LINK xgc_xrpc::http)
    xgc_xrpc_test(wire tests/wire_test.cpp LINK xgc_xrpc::http)
    add_executable(xgc-xrpc-events-interop-server tests/http_events_peer.cpp)
    target_link_libraries(xgc-xrpc-events-interop-server PRIVATE xgc_xrpc::http Threads::Threads)
    xgc_xrpc_boost_json_test(wire)
    target_compile_definitions(xrpc_cpp_wire_test PRIVATE
      XRPC_WIRE_FIXTURE="${CMAKE_CURRENT_SOURCE_DIR}/../contracts/fixtures/wire.json")
  endif()
  if("json_http" IN_LIST _xrpc_components)
    xgc_xrpc_test(json_http tests/json_http_test.cpp LINK xgc_xrpc::json_http)
  endif()
  if("udp" IN_LIST _xrpc_components)
    # The tests reach the library's internals (codec, address helpers) through
    # its exported symbols and the private headers in src/.
    xgc_xrpc_test(method tests/method_test.cpp LINK xgc_xrpc::udp)
    xgc_xrpc_test(method_udp tests/method_udp_test.cpp LINK xgc_xrpc::udp)
    xgc_xrpc_test(udp_wire tests/udp_wire_test.cpp LINK xgc_xrpc::udp)
    xgc_xrpc_test(udp_server tests/udp_server_test.cpp LINK xgc_xrpc::udp ARGS 127.0.0.1)
    # IPv6 loopback, or a private one made in a user+network namespace; exit 77
    # (skipped) where neither exists. See the comment in the test.
    add_test(NAME xrpc_cpp_udp_server_ipv6 COMMAND xrpc_cpp_udp_server_test ::1)
    set_tests_properties(xrpc_cpp_udp_server_ipv6 PROPERTIES TIMEOUT 60 SKIP_RETURN_CODE 77)
    set_tests_properties(xrpc_cpp_udp_server PROPERTIES TIMEOUT 60)
    # The peer of the cross-language tests: a fixed command line and READY line
    # (see the header of the source); the Go interop test starts this binary.
    add_executable(xgc-xrpc-udp-interop-server tests/udp_interop_server.cpp)
    target_compile_features(xgc-xrpc-udp-interop-server PRIVATE cxx_std_17)
    target_compile_options(xgc-xrpc-udp-interop-server PRIVATE ${_xrpc_test_flags})
    target_link_libraries(xgc-xrpc-udp-interop-server PRIVATE xgc_xrpc::udp Threads::Threads)
    xgc_xrpc_test(udp_interop tests/udp_interop_test.cpp LINK xgc_xrpc::udp
      ARGS $<TARGET_FILE:xgc-xrpc-udp-interop-server>)
    add_dependencies(xrpc_cpp_udp_interop_test xgc-xrpc-udp-interop-server)
  endif()
  if("http" IN_LIST _xrpc_components AND "udp" IN_LIST _xrpc_components)
    # One router on both transports, as a separate process: the peer of the
    # cross-language method tests (see the header of the source).
    add_executable(xgc-xrpc-method-interop-server tests/method_interop_server.cpp)
    target_compile_features(xgc-xrpc-method-interop-server PRIVATE cxx_std_17)
    target_compile_options(xgc-xrpc-method-interop-server PRIVATE ${_xrpc_test_flags})
    target_link_libraries(xgc-xrpc-method-interop-server PRIVATE xgc_xrpc::http xgc_xrpc::udp Threads::Threads)
    xgc_xrpc_test(method_interop tests/method_interop_test.cpp LINK xgc_xrpc::http xgc_xrpc::udp
      ARGS $<TARGET_FILE:xgc-xrpc-method-interop-server>)
    add_dependencies(xrpc_cpp_method_interop_test xgc-xrpc-method-interop-server)
  endif()
  if("grpc" IN_LIST _xrpc_components)
    find_program(xgc_xrpcGrpcPlugin grpc_cpp_plugin)
    if(NOT xgc_xrpcGrpcPlugin)
      message(FATAL_ERROR "gRPC fixture generation requires grpc_cpp_plugin")
    endif()
    set(grpc_fixture_dir "${CMAKE_CURRENT_BINARY_DIR}/grpc-fixture")
    file(MAKE_DIRECTORY "${grpc_fixture_dir}/google/rpc")
    add_custom_command(OUTPUT
      "${grpc_fixture_dir}/grpc_fixture.pb.cc" "${grpc_fixture_dir}/grpc_fixture.pb.h"
      "${grpc_fixture_dir}/grpc_fixture.grpc.pb.cc" "${grpc_fixture_dir}/grpc_fixture.grpc.pb.h"
      COMMAND protobuf::protoc --cpp_out=${grpc_fixture_dir} --grpc_out=${grpc_fixture_dir}
        --plugin=protoc-gen-grpc=${xgc_xrpcGrpcPlugin}
        --proto_path=${CMAKE_CURRENT_SOURCE_DIR}/tests
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/grpc_fixture.proto
      DEPENDS tests/grpc_fixture.proto VERBATIM)
    # Vendored googleapis messages: the test decodes the hand-written
    # application-error marker with generated code. Never part of the SDK.
    add_custom_command(OUTPUT
      "${grpc_fixture_dir}/google/rpc/status.pb.cc" "${grpc_fixture_dir}/google/rpc/status.pb.h"
      "${grpc_fixture_dir}/google/rpc/error_details.pb.cc" "${grpc_fixture_dir}/google/rpc/error_details.pb.h"
      COMMAND protobuf::protoc --cpp_out=${grpc_fixture_dir}
        --proto_path=${CMAKE_CURRENT_SOURCE_DIR}/tests/proto
        --proto_path=${Protobuf_INCLUDE_DIRS}
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/proto/google/rpc/status.proto
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/proto/google/rpc/error_details.proto
      DEPENDS tests/proto/google/rpc/status.proto tests/proto/google/rpc/error_details.proto VERBATIM)
    xgc_xrpc_test(grpc tests/grpc_test.cpp LINK xgc_xrpc::grpc protobuf::libprotobuf OpenSSL::Crypto
      SOURCES
        "${grpc_fixture_dir}/grpc_fixture.pb.cc" "${grpc_fixture_dir}/grpc_fixture.grpc.pb.cc"
        "${grpc_fixture_dir}/google/rpc/status.pb.cc" "${grpc_fixture_dir}/google/rpc/error_details.pb.cc")
    # Generated code is not held to the SDK's warning level.
    target_include_directories(xrpc_cpp_grpc_test SYSTEM PRIVATE "${grpc_fixture_dir}")
    set_source_files_properties(
      "${grpc_fixture_dir}/grpc_fixture.pb.cc" "${grpc_fixture_dir}/grpc_fixture.grpc.pb.cc"
      "${grpc_fixture_dir}/google/rpc/status.pb.cc" "${grpc_fixture_dir}/google/rpc/error_details.pb.cc"
      PROPERTIES COMPILE_OPTIONS -w)
  endif()
endif()
