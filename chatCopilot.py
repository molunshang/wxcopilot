from wxauto import WeChat   # 开源版
from wxauto import uiautomation as uia
from wxauto.ui.sessionbox import SessionElement

import time
import random


class SessionManager:
    def __init__(self):
        self.filter = set()
        self.sessions = list()

    def add(self, session: SessionElement):
        if session.name not in self.filter:
            self.filter.add(session.name)
            self.sessions.append(session)
            return True
        return False

    def addAll(self, session_list: list[SessionElement]):
        added = 0
        for session in session_list:
            if self.add(session):
                added += 1
        return added

    def getSessions(self):
        return self.sessions
    
    def clear(self):
        self.filter = set()
        self.sessions = list()


class ChatCopilot(WeChat):
    def __init__(self, debug: bool = False, **kwargs):
        # 初始化微信实例
        super().__init__(debug=debug, **kwargs)
        self.sessionManager = SessionManager()

    def getSessions(self):
        sessionbox = self.core.sessionbox
        scrollList = sessionbox.session_list.GetScrollPattern()
        if scrollList is None:
            return []
        r = random.Random()
        times = 0
        while times < 3:
            items = self.GetSession()
            add = self.sessionManager.addAll(items)
            if add <= 0:
                times += 1
                continue
            times = 0
            sessionbox.control.WheelDown(
                waitTime=1, wheelTimes=r.randint(5, 7))
        return self.sessionManager.getSessions()
    
    def clearSessions(self):
        self.sessionManager.clear()

    def getHwnd(self):
        return self.core.HWND
