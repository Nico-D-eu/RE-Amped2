/* Python as a program of its own, for the build on the device
 * (docs/android.md, "Building on the device"). Android only lets an app start
 * programs that came inside its APK as lib/<abi>/lib*.so, so this small one is
 * packed as libpyrun.so and the interpreter it calls as libpython3.14.so. */
extern int Py_BytesMain(int argc, char **argv);

int main(int argc, char **argv)
{
    return Py_BytesMain(argc, argv);
}
