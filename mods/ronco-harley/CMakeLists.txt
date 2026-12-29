cmake_minimum_required(VERSION 3.21)
project(RoncoHarley CXX RC)

if(NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
  message(FATAL_ERROR "ViceHook plugins are x64 only")
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")  # no VC++ redist needed

# The ModDev kit's SDKs: the same version as the installed ViceHook.dll, or older.
set(MODDEV "${CMAKE_SOURCE_DIR}/../../../ModDev" CACHE PATH "The ModDev kit")
set(VICEHOOK_SDK "${MODDEV}/sdk/vicehook-0.27.0" CACHE PATH "ViceHook SDK folder (inc/ and lib/)")
set(KEROSENE_ADDON "${MODDEV}/sdk/kerosene-addon-1.3" CACHE PATH "Folder with kerosene_addon.h")

# What preparar.py makes, outside Git: the sounds and the numbers from the game's sound table.
set(LOCAL "${CMAKE_SOURCE_DIR}/../../local/ronco-harley" CACHE PATH "preparar.py's folder")
if(NOT EXISTS "${LOCAL}/gerado/som_reserva.h")
  message(FATAL_ERROR "Run preparar.py first")
endif()

add_library(RoncoHarley SHARED src/plugin.cpp src/ronco.rc)
set_target_properties(RoncoHarley PROPERTIES SUFFIX ".asi")
target_include_directories(RoncoHarley PRIVATE "${VICEHOOK_SDK}/inc" "${KEROSENE_ADDON}" "${LOCAL}/gerado" "${LOCAL}")
target_link_libraries(RoncoHarley PRIVATE "${VICEHOOK_SDK}/lib/ViceHook.lib" xaudio2)
target_compile_definitions(RoncoHarley PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_compile_options(RoncoHarley PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/W4 /WX /utf-8>)
set_source_files_properties(src/ronco.rc PROPERTIES OBJECT_DEPENDS
  "${LOCAL}/banco/ronco.wav;${LOCAL}/banco/ronco.txt;${LOCAL}/banco/partida.wav;${LOCAL}/banco/pops.wav")

# The SDK's simulator with a motorcycle that exists (test/sim_moto.cpp), in build/vhsim-moto.
add_library(vhsim_moto_vicehook SHARED test/sim_moto.cpp)
add_executable(vhsim-moto "${VICEHOOK_SDK}/sim/run.cpp")
foreach(t vhsim_moto_vicehook vhsim-moto)
  set_target_properties(${t} PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/vhsim-moto$<0:>"
    ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/vhsim-moto/lib$<0:>")
  target_include_directories(${t} PRIVATE "${VICEHOOK_SDK}/sim" "${LOCAL}/gerado")
  target_compile_definitions(${t} PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN _CRT_SECURE_NO_WARNINGS)
endforeach()
set_target_properties(vhsim_moto_vicehook PROPERTIES OUTPUT_NAME ViceHook)
add_dependencies(vhsim-moto vhsim_moto_vicehook)

# Checks the engine sound inside the .asi, without the game or speakers.
add_executable(sound_check test/sound_check.cpp)
target_link_libraries(sound_check PRIVATE xaudio2)
# Checks the silencing on a made-up sound table.
add_executable(mute_check test/mute_check.cpp)
target_include_directories(mute_check PRIVATE "${LOCAL}/gerado")
foreach(t sound_check mute_check)
  target_compile_definitions(${t} PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
endforeach()
