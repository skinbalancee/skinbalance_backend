import { createHmac } from 'node:crypto';
import { HttpException, HttpStatus, Injectable, Logger } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';

export interface ChatbotAnswer {
  reply: string;
  needsDoctor: boolean;
  disclaimer: string;
}

export interface ChatbotMessage {
  message: string;
  reply: string;
  createdAt: string;
}

export interface ChatbotScanPayload {
  scan_id: string;
  jenis_kulit: string;
  masalah: { label: string }[];
}

/**
 * Penghubung ke chatbot-service (Python). CHATBOT_URL kosong = tidak dipakai.
 * Sesi chatbot ditentukan server dari id user, sehingga klien tidak bisa membuka sesi orang lain.
 */
@Injectable()
export class ChatbotClientService {
  private readonly logger = new Logger(ChatbotClientService.name);

  constructor(private readonly config: ConfigService) {}

  get enabled(): boolean {
    return !!this.config.get<string>('CHATBOT_URL');
  }

  /** null = layanan tidak bisa dipakai, pemanggil memakai jawaban berbasis aturan. */
  async ask(userId: string, message: string, scan: ChatbotScanPayload | null): Promise<ChatbotAnswer | null> {
    if (!this.enabled) return null;
    const sessionId = this.sessionId(userId);
    try {
      const res = await this.request('/chat', 'POST', sessionId, {
        session_id: sessionId,
        user_id: sessionId,
        message,
        ...(scan ? { scan } : {}),
      });
      if (res.status === 429) {
        throw new HttpException('Terlalu banyak pesan. Coba lagi nanti.', HttpStatus.TOO_MANY_REQUESTS);
      }
      if (!res.ok) {
        this.logger.error(`Chatbot menjawab ${res.status}`);
        return null;
      }
      const body = (await res.json()) as { answer?: unknown; needs_doctor?: unknown; disclaimer?: unknown };
      if (typeof body.answer !== 'string' || !body.answer) {
        this.logger.error('Respons chatbot tidak sesuai kontrak');
        return null;
      }
      return {
        reply: body.answer,
        needsDoctor: body.needs_doctor === true,
        disclaimer: typeof body.disclaimer === 'string' ? body.disclaimer : '',
      };
    } catch (e) {
      if (e instanceof HttpException) throw e;
      this.logger.error(`Gagal menghubungi chatbot: ${(e as Error).message}`);
      return null;
    }
  }

  /** Riwayat percakapan user. null = chatbot-service tidak bisa dihubungi. */
  async history(userId: string): Promise<ChatbotMessage[] | null> {
    if (!this.enabled) return null;
    const sessionId = this.sessionId(userId);
    try {
      const res = await this.request(`/rooms/${sessionId}/pesan?user_id=${sessionId}`, 'GET', sessionId);
      if (res.status === 404) return []; // belum pernah chat
      if (!res.ok) return null;
      const body = (await res.json()) as { pesan?: { pertanyaan: string; jawaban: string; waktu: number }[] };
      return (body.pesan ?? []).map((p) => ({
        message: p.pertanyaan,
        reply: p.jawaban,
        createdAt: new Date(p.waktu * 1000).toISOString(),
      }));
    } catch (e) {
      this.logger.error(`Gagal mengambil riwayat chatbot: ${(e as Error).message}`);
      return null;
    }
  }

  /** Hapus profil, scan, dan riwayat percakapan user di chatbot-service. */
  async forget(userId: string): Promise<boolean> {
    if (!this.enabled) return false;
    const sessionId = this.sessionId(userId);
    try {
      const res = await this.request(`/sesi/${sessionId}?user_id=${sessionId}`, 'DELETE', sessionId);
      if (!res.ok) return false;
      return ((await res.json()) as { dihapus?: boolean }).dihapus === true;
    } catch (e) {
      this.logger.error(`Gagal menghapus sesi chatbot: ${(e as Error).message}`);
      return false;
    }
  }

  private sessionId(userId: string): string {
    return createHmac('sha256', this.config.getOrThrow<string>('JWT_SECRET'))
      .update(`chatbot:${userId}`)
      .digest('hex')
      .slice(0, 32);
  }

  private request(path: string, method: string, sessionId: string, json?: unknown): Promise<Response> {
    const base = this.config.getOrThrow<string>('CHATBOT_URL').replace(/\/+$/, '');
    const key = this.config.get<string>('CHATBOT_API_KEY');
    return fetch(base + path, {
      method,
      headers: {
        'Content-Type': 'application/json',
        'X-Forwarded-For': sessionId,
        ...(key ? { 'X-API-Key': key } : {}),
      },
      body: json === undefined ? undefined : JSON.stringify(json),
      signal: AbortSignal.timeout(Number(this.config.get<string>('CHATBOT_TIMEOUT_MS', '30000'))),
    });
  }
}
