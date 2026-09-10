# OSError: PortAudio library not found
On Linux, sounddevice requires the system library libportaudio2 (or portaudio19-dev). Because this system package is not installed on your Ubuntu/Debian machine yet, Python cannot connect to the sound drivers.

### How to Fix the Error:
install the PortAudio system library:

```sudo apt-get update && sudo apt-get install -y libportaudio2```
portaudio19-dev is a whole picture, cross platform so we don't need it