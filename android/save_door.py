#!/usr/bin/env python3
"""Puts RecompLauncher's Save Door into a copy of the manifest, in place of
its SAVE_DOOR mark: python android/save_door.py AndroidManifest.xml"""
import sys

BLOCK = """<provider android:name="com.recomplauncher.savedoor.RecompSaveDoor"
            android:authorities="org.reamped2.app.recompsaves"
            android:exported="true">
            <meta-data android:name="recomplauncher.saves"
                android:value="{external}/game/UDATA" />
        </provider>"""
QUERY = """<queries>
        <package android:name="com.recomplauncher.app" />
    </queries>
    <application """

p = sys.argv[1]
s = open(p, encoding="utf-8").read()
if "<!-- SAVE_DOOR -->" not in s:
    sys.exit("no SAVE_DOOR mark in " + p)
s = s.replace("<!-- SAVE_DOOR -->", BLOCK).replace("<application ", QUERY, 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)
