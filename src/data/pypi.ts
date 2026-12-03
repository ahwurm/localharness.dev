// The latest localharness release on PyPI, fetched once per build; null on any failure.
export const pypiVersion: string | null = await fetch('https://pypi.org/pypi/localharness/json', { signal: AbortSignal.timeout(3000) })
  .then((r) => (r.ok ? r.json() : null))
  .then((j) => (typeof j?.info?.version === 'string' && /^[\w.+-]{1,20}$/.test(j.info.version) ? j.info.version : null))
  .catch(() => null);
