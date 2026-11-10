import { api } from "./apiClient.js";

// Complete collections are needed for schedules and selection controls.
export async function fetchCollection(path, params = {}) {
  let page = 1;
  const results = [];
  let data;
  do {
    data = (await api.get(path, { params: { ...params, page } })).data;
    results.push(...(data.results || []));
    page += 1;
  } while (data.next);
  return { ...data, results, next: null, previous: null };
}
