import { apiBlob } from '@/lib/api';

export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** A plain link can't carry the bearer token, so fetch the file and save the blob. */
export async function downloadDocument(id: string, fileName: string): Promise<void> {
  saveBlob(await apiBlob(`/api/documents/${id}/download`), fileName);
}
