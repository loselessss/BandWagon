"""Run unittest discovery with Qt's deferred cleanup between headless tests."""
import unittest

from PyQt5.QtCore import QCoreApplication, QEvent


class QtTestResult(unittest.TextTestResult):
    def stopTest(self, test):
        super().stopTest(test)
        # Unlike app.exec_(), unittest does not return to the Qt event loop.
        # Dispose closed windows without triggering unrelated timers or input.
        if QCoreApplication.instance() is not None:
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


class QtTestRunner(unittest.TextTestRunner):
    resultclass = QtTestResult


if __name__ == "__main__":
    unittest.main(module=None, testRunner=QtTestRunner)
