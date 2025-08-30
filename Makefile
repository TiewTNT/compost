build:
	./.venv/Scripts/python.exe -m nuitka --output-dir=./build --onefile --standalone --msvc=latest --report=compile-report.xml --enable-plugin=pyside6 --include-data-dir=assets=assets --include-data-dir=app_data=app_data --include-data-dir=compose=compose main.py

build-gui:
	./.venv/Scripts/python.exe -m nuitka --output-dir=./build --onefile --standalone --msvc=latest --report=compile-report.xml --enable-plugin=pyside6 --windows-console-mode=disable --include-data-dir=assets=assets --include-data-dir=app_data=app_data --include-data-dir=compose=compose main.py 
