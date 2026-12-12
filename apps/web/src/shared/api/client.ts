export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly code?: string) { super(message); }
}

export async function requestResponse(path: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(`/api/${path}`, { ...init, credentials: 'same-origin' });
  if (!response.ok) {
    const error = response.headers.get('content-type')?.includes('application/json')
      ? await response.json() as { message?: string | string[]; code?: string }
      : {};
    const message = Array.isArray(error.message) ? error.message[0] : error.message;
    throw new ApiError(response.status, message ?? 'The workspace is unavailable. Try again.', error.code);
  }
  return response;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await requestResponse(path, init);
  return (response.status === 204 ? undefined : await response.json()) as T;
}
