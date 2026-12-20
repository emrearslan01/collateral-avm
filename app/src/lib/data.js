// Loads the JSON files written by src/export/app_data.py. Each file is fetched once.
import { useEffect, useState } from "react";

const cache = new Map();

export function fetchData(name) {
  if (!cache.has(name)) {
    const url = `${import.meta.env.BASE_URL}data/${name}.json`;
    cache.set(name, fetch(url).then((response) => {
      if (!response.ok) throw new Error(`Could not load ${name}.json (${response.status})`);
      return response.json();
    }));
  }
  return cache.get(name);
}

// const { data, error } = useData("metrics", "valuation");  -> data = { metrics, valuation } or null
export function useData(...names) {
  const [state, setState] = useState({ data: null, error: null });
  const key = names.join(",");
  useEffect(() => {
    let active = true;
    Promise.all(names.map(fetchData))
      .then((values) => active && setState({ data: Object.fromEntries(names.map((n, i) => [n, values[i]])), error: null }))
      .catch((error) => active && setState({ data: null, error }));
    return () => { active = false; };
  }, [key]);
  return state;
}
