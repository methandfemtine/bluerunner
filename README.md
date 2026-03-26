i have a script setup for my rofi to auto run it under a python enviroment


```
#!/bin/bash

cd /home/USERNAME/tools/bluerunner || exit
if [ ! -d "bluerunner" ]; then
    python -m venv bluerunner
fi

source bluerunner/bin/activate
python bluerunner.py
```

if you need help hmu i guess
