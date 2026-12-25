import {useEffect, useState} from "react";
import {notificationCount, notificationScope} from "./notificationApi.js";

export default function useNotificationCount(session, route) {
  const scope = notificationScope(session);
  const [snapshot, setSnapshot] = useState(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!scope) {setSnapshot(null); return;}
    let current;
    let active = true;
    function refresh() {
      current?.abort();
      const controller = new AbortController();
      current = controller;
      notificationCount(controller.signal).then(count => {
        if (active && !controller.signal.aborted) setSnapshot({scope, count});
      }).catch(() => {
        if (active && !controller.signal.aborted) setSnapshot({scope, count:null});
      });
    }
    refresh();
    const timer = window.setInterval(refresh, 30000);
    window.addEventListener("focus", refresh);
    return () => {
      active = false;
      current?.abort();
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [scope, route, version]);

  return {scope, count: snapshot?.scope === scope ? snapshot.count : null, refresh: () => setVersion(v => v + 1)};
}
