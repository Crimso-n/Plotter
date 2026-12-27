# Compiles what has no ready-made file for Android: the program's start and Pillow. build_apk.py calls it with
# PYTHON (Python's folder), PILLOW, LCMS (their sources) and MADE (where the finished libjpeg and libwebp are).
cmake_minimum_required(VERSION 3.22)
project(drawing_robot C)
include_directories(${PYTHON}/include/python3.14 ${MADE}/include)
link_directories(${PYTHON}/jniLibs/${ANDROID_ABI} ${MADE}/lib)
link_libraries(python3.14)

add_library(main_${ANDROID_ABI} MODULE main.c)
target_link_options(main_${ANDROID_ABI} PRIVATE -Wl,-soname,libSDL3.so)      # the name PyJNIus asks for, see main.c

file(GLOB IMAGING ${PILLOW}/src/libImaging/*.c)
foreach(name _imaging decode encode map display outline path)
    list(APPEND IMAGING ${PILLOW}/src/${name}.c)
endforeach()
add_library(_imaging MODULE ${IMAGING})
file(STRINGS ${PILLOW}/src/PIL/_version.py VERSION REGEX "^__version__")
string(REGEX MATCH "\"[^\"]+\"" VERSION ${VERSION})
target_compile_definitions(_imaging PRIVATE HAVE_LIBJPEG HAVE_LIBZ PILLOW_VERSION=${VERSION})
target_link_libraries(_imaging jpeg z m)

add_library(_webp MODULE ${PILLOW}/src/_webp.c ${PILLOW}/src/libImaging/Mode.c)
target_link_libraries(_webp webpmux webpdemux webp sharpyuv cpufeatures-webp m)

file(GLOB LCMS_FILES ${LCMS}/src/*.c)
add_library(_imagingcms MODULE ${PILLOW}/src/_imagingcms.c ${PILLOW}/src/libImaging/Mode.c ${LCMS_FILES})
target_include_directories(_imagingcms PRIVATE ${LCMS}/include)
target_link_libraries(_imagingcms m)
set_target_properties(_imaging _webp _imagingcms PROPERTIES PREFIX "")
