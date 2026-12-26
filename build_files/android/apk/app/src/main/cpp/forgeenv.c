#include <jni.h>
#include <stdlib.h>
JNIEXPORT void JNICALL
Java_org_blender_blender_BlenderActivity_nativeSetEnv(JNIEnv *env, jobject thiz,
                                                      jstring name, jstring value) {
  const char *n = (*env)->GetStringUTFChars(env, name, NULL);
  const char *v = (*env)->GetStringUTFChars(env, value, NULL);
  if (n && v) setenv(n, v, 1);
  if (n) (*env)->ReleaseStringUTFChars(env, name, n);
  if (v) (*env)->ReleaseStringUTFChars(env, value, v);
}
