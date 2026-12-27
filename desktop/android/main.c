/* What Qt loads and starts as the program: it starts Python, and Python runs drawing_robot. */
#include <Python.h>
#include <jni.h>

static JavaVM *java;

JNIEXPORT jint JNI_OnLoad(JavaVM *vm, void *reserved)
{
    java = vm;
    return JNI_VERSION_1_6;
}

/* PyJNIus asks libSDL3.so for the way into Java, by this name. There is no SDL here: this library answers instead (see CMakeLists.txt). */
JNIEXPORT JNIEnv *SDL_GetAndroidJNIEnv(void)
{
    JNIEnv *env = NULL;
    (*java)->AttachCurrentThread(java, &env, NULL);
    return env;
}

/* Qt calls it in a thread of its own, so the screen stays alive while files are unpacked. */
JNIEXPORT int main(int argc, char **argv)
{
    JNIEnv *env = SDL_GetAndroidJNIEnv();
    jclass app = (*env)->FindClass(env, "org/drawingrobot/Main");
    jstring folder = (*env)->CallStaticObjectMethod(env, app, (*env)->GetStaticMethodID(env, app, "files", "()Ljava/lang/String;"));
    if (!folder)
        return 1;                       /* Main has said why */
    const char *path = (*env)->GetStringUTFChars(env, folder, NULL);

    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.write_bytecode = 0;
    config.module_search_paths_set = 1;
    PyStatus status = PyConfig_SetBytesString(&config, &config.home, path);
    if (!PyStatus_Exception(status))
        status = PyWideStringList_Append(&config.module_search_paths, config.home);
    if (!PyStatus_Exception(status))
        status = PyConfig_SetString(&config, &config.run_command, L"import sys\nfrom drawing_robot.app import main\nsys.exit(main())\n");
    if (!PyStatus_Exception(status))
        status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status))
        Py_ExitStatusException(status);
    return Py_RunMain();
}
