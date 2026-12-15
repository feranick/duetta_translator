@echo off
rem duettat - the duetta-translator command line (installed by duettat-setup)
"%~dp0..\python\python.exe" -m duetta_translator.cli %*
