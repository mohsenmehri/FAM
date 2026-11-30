"""Offline tests for the FAM database backup/verify/drill tooling.

Runs without Flask, a browser or a VM. The restore drill only ever targets a
throwaway file inside a temp directory; the live database and service are not
involved. The source backup must remain byte-for-byte identical afterwards.
"""
import hashlib
import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

import sys

PACKAGE = Path(__file__).resolve().parents[1]
if str(PACKAGE / 'server') not in sys.path:
    sys.path.insert(0, str(PACKAGE / 'server'))
spec = importlib.util.spec_from_file_location('fam_manage', PACKAGE / 'server' / 'manage.py')
manage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(manage)

SCHEMA = '''
CREATE TABLE state(id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, epoch TEXT NOT NULL, payload TEXT NOT NULL, saved_at INTEGER NOT NULL);
CREATE TABLE users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role INTEGER NOT NULL, enabled INTEGER NOT NULL, regions TEXT NOT NULL, sheets TEXT NOT NULL, categories TEXT, permissions TEXT, revision TEXT NOT NULL, salt TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE settings(id INTEGER PRIMARY KEY CHECK(id=1), users_revision INTEGER NOT NULL, idle_timeout_minutes INTEGER NOT NULL DEFAULT 10, settings_revision INTEGER NOT NULL DEFAULT 0);
CREATE TABLE sessions(token TEXT PRIMARY KEY, user_id TEXT NOT NULL, user_revision TEXT NOT NULL, csrf TEXT NOT NULL, expires INTEGER NOT NULL, last_activity INTEGER NOT NULL DEFAULT 0);
CREATE TABLE receipts(user_id TEXT NOT NULL, request_id TEXT NOT NULL, digest TEXT NOT NULL, response TEXT NOT NULL, PRIMARY KEY(user_id,request_id));
CREATE TABLE audit(revision INTEGER PRIMARY KEY, at INTEGER NOT NULL, actor TEXT NOT NULL, names TEXT NOT NULL, snapshot TEXT NOT NULL);
CREATE TABLE undo(user_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT);
CREATE TABLE attempts(bucket TEXT PRIMARY KEY, started INTEGER NOT NULL, failures INTEGER NOT NULL);
CREATE TABLE academy_progress(user_id TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at INTEGER NOT NULL, revision INTEGER NOT NULL DEFAULT 0);
CREATE TABLE academy_progress_backups(user_id TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL, saved_at INTEGER NOT NULL, PRIMARY KEY(user_id, revision));
'''
WORKBOOK = {'v': 2, 'order': [], 'sheets': {}, 'lockedSheets': {}, 'categoryConfig': None, 'regionConfig': None, 'panelProtected': True}


def build_backup(path, *, admin=True, state=True):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    if state:
        db.execute('INSERT INTO state VALUES(1,7,?,?,?)', ('epoch-1', json.dumps(WORKBOOK), 1000))
    db.execute('INSERT INTO settings(id,users_revision) VALUES(1,3)')
    db.execute("INSERT INTO audit VALUES(1,1000,'admin','CONTROL_PANEL','{}')")
    db.execute("INSERT INTO academy_progress VALUES('u-2','{}',123,0)")
    db.execute("INSERT INTO academy_progress_backups VALUES('u-2',0,'{}',123)")
    db.execute("INSERT INTO users VALUES('u-1','op1','Operator',3,1,'[]','[]',NULL,NULL,'rev-2','s','h')")
    if admin:
        db.execute("INSERT INTO users VALUES('u-admin','admin','admin',1,1,'[]','[]','[]','[\"manage-users\"]','rev-1','s','h')")
    db.commit()
    db.close()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class BackupToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='fam-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def backup(self, name='backup.sqlite3', **kw):
        path = self.root / name
        build_backup(path, **kw)
        return path

    def test_verify_accepts_a_valid_backup(self):
        path = self.backup()
        report = manage.verify_backup(path)
        self.assertEqual(report['integrity'], 'ok')
        self.assertGreaterEqual(report['counts']['users'], 2)
        self.assertEqual(report['counts']['academyBackups'], 1)

    def test_verify_rejects_missing_file(self):
        with self.assertRaises(ValueError):
            manage.verify_backup(self.root / 'nope.sqlite3')

    def test_verify_rejects_corrupt_file(self):
        path = self.root / 'corrupt.sqlite3'
        path.write_bytes(b'not a sqlite database at all' + b'\0' * 64)
        with self.assertRaises((ValueError, sqlite3.Error)):
            manage.verify_backup(path)

    def test_verify_rejects_missing_state_row(self):
        path = self.backup('nostate.sqlite3', state=False)
        with self.assertRaises(ValueError):
            manage.verify_backup(path)

    def test_verify_rejects_backup_without_active_manager(self):
        path = self.backup('noadmin.sqlite3', admin=False)
        with self.assertRaises(ValueError):
            manage.verify_backup(path)

    def test_drill_restores_into_a_throwaway_target_and_keeps_source(self):
        path = self.backup()
        before = sha256(path)
        report = manage.drill_backup(path)
        self.assertEqual(report['drill'], 'ok')
        self.assertTrue(report['sourceUnchanged'])
        self.assertGreaterEqual(report['targetCounts']['users'], 2)
        self.assertTrue(report['sourceUnchanged'] and sha256(path) == before)

    def test_drill_rejects_corrupt_backup(self):
        path = self.root / 'corrupt2.sqlite3'
        path.write_bytes(os.urandom(512))
        with self.assertRaises((ValueError, sqlite3.Error)):
            manage.drill_backup(path)
        self.assertFalse(list(self.root.glob('**/fam-drill-target.sqlite3')), 'drill target must not linger')

    def test_cli_verify_and_drill_roundtrip(self):
        path = self.backup('cli.sqlite3')
        import subprocess, sys
        for command in ('verify', 'drill'):
            with self.subTest(command=command):
                result = subprocess.run(
                    [sys.executable, str(PACKAGE / 'server' / 'manage.py'), command, '--input', str(path)],
                    capture_output=True, text=True, timeout=120, cwd=PACKAGE / 'server')
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
