import { useSession } from '@/auth/session';

const BASE: string = import.meta.env.VITE_API_URL || '';

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
  ) {
    super(`${status}: ${detail}`);
  }
}

interface Options {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  /** Plain objects go as JSON, FormData goes as is. */
  body?: unknown;
}

async function request(path: string, { method = 'GET', body }: Options): Promise<Response> {
  const headers = new Headers();
  const { token, signOut } = useSession.getState();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers.set('Content-Type', 'application/json');

  const response = await fetch(BASE + path, {
    method,
    headers,
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
  if (response.ok) return response;
  // Without a token a 401 is a failed sign-in, not an expired session.
  if (response.status === 401 && token) signOut();
  throw new ApiError(response.status, await readDetail(response));
}

async function readDetail(response: Response): Promise<string> {
  try {
    const { detail } = (await response.json()) as { detail?: unknown };
    return typeof detail === 'string' ? detail : 'invalid_request';
  } catch {
    return response.statusText;
  }
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const response = await request(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function apiBlob(path: string, options: Options = {}): Promise<Blob> {
  return (await request(path, options)).blob();
}

export function formOf(fields: Record<string, string | File | undefined>): FormData {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== '') form.append(key, value);
  }
  return form;
}
