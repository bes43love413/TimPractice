import {useEffect, useState} from "react";
import {nextFilters, readCatalogFilters, saveCatalogFilters} from "./catalogExperience.js";

const storage = () => window.sessionStorage;
export default function useCatalogFilters() {
  const [filters,set] = useState(()=>readCatalogFilters(storage));
  useEffect(()=>{saveCatalogFilters(storage,filters);},[filters]);
  return [filters,update=>set(prev=>nextFilters(prev,update))];
}
