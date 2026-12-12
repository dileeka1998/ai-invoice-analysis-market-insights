import { BadRequestException, PayloadTooLargeException, UnsupportedMediaTypeException } from '@nestjs/common';
import { MediaType } from '../models/upload-job';

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const pngSignature = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const extensions: Record<MediaType, string[]> = {
  'application/pdf': ['pdf'],
  'image/png': ['png'],
  'image/jpeg': ['jpg', 'jpeg'],
};

export interface UploadedInvoice {
  originalname: string;
  buffer: Buffer;
}

function detectType(buffer: Buffer): MediaType | undefined {
  if (/^%PDF-(1\.[0-7]|2\.0)(\r|\n)/.test(buffer.subarray(0, 16).toString('latin1'))) return 'application/pdf';
  if (buffer.length >= 33 && buffer.subarray(0, 8).equals(pngSignature) &&
      buffer.readUInt32BE(8) === 13 && buffer.subarray(12, 16).toString('ascii') === 'IHDR') return 'image/png';
  if (buffer.length >= 4 && buffer[0] === 0xff && buffer[1] === 0xd8 && buffer[2] === 0xff) return 'image/jpeg';
}

export function validateUpload(file: UploadedInvoice | undefined) {
  if (!file?.buffer.length) throw new BadRequestException('Choose a file to upload.');
  if (file.buffer.length > MAX_UPLOAD_BYTES) throw new PayloadTooLargeException('Choose a file of 10 MiB or less.');
  const mediaType = detectType(file.buffer);
  if (!mediaType) throw new UnsupportedMediaTypeException('Upload a PDF, PNG, or JPEG file.');
  // Multipart filenames arrive as Latin-1 octets in Multer. Browsers normally send UTF-8.
  const decoded = /[^\u0000-\u00ff]/.test(file.originalname)
    ? file.originalname : Buffer.from(file.originalname, 'latin1').toString('utf8');
  const original = decoded.includes('\uFFFD') ? file.originalname : decoded;
  const filename = original.split(/[/\\]/).at(-1)?.replace(/[\u0000-\u001f\u007f]/g, '').trim();
  if (!filename || filename.length > 200) throw new BadRequestException('Use a filename of 200 characters or less.');
  const extension = filename.slice(filename.lastIndexOf('.') + 1).toLowerCase();
  if (!filename.includes('.') || !extensions[mediaType].includes(extension)) {
    throw new UnsupportedMediaTypeException('The filename extension does not match the detected file type.');
  }
  return { filename, mediaType, content: file.buffer, byteLength: file.buffer.length };
}
