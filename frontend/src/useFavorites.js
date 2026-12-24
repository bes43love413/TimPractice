import {useEffect, useRef, useState} from "react";
import {favoriteKey, readFavorites, toggleId, writeFavorites} from "./catalogState.js";

const getStore = () => window.localStorage;
// Only public placement IDs, never account or application details.
export default function useFavorites() {
  const [saved, setSaved] = useState(() => readFavorites(getStore));
  const latest = useRef(saved);
  function accept(next) { latest.current = next; setSaved(next); }
  useEffect(() => {
    const sync = event => {
      if (event.key === favoriteKey || event.key == null) {
        const updated = readFavorites(getStore);
        if (updated.persistent) accept(updated);
      }
    };
    window.addEventListener("storage",sync);
    return () => window.removeEventListener("storage",sync);
  }, []);
  function toggle(id) {
    const current = latest.current;
    const disk = current.persistent ? readFavorites(getStore) : current;
    const ids = toggleId(disk.persistent ? disk.ids : current.ids, id);
    accept({ids, persistent:writeFavorites(getStore, ids)});
  }
  return {...saved, toggle};
}
