import { Body, Controller, Delete, HttpCode, Post } from '@nestjs/common';
import { CurrentUser } from '../common/decorators/current-user.decorator.js';
import type { AuthUser } from '../common/decorators/current-user.decorator.js';
import { ChatbotService } from './chatbot.service.js';
import { ChatMessageDto } from './dto/chat-message.dto.js';

@Controller('chatbot')
export class ChatbotController {
  constructor(private readonly chatbot: ChatbotService) {}

  /** Tanya chatbot skincare (memakai scan terakhir user). */
  @Post()
  @HttpCode(200)
  chat(@CurrentUser() user: AuthUser, @Body() dto: ChatMessageDto) {
    return this.chatbot.reply(user.id, dto.message);
  }

  /** Hapus riwayat percakapan (mis. saat logout). */
  @Delete('session')
  forget(@CurrentUser() user: AuthUser) {
    return this.chatbot.forget(user.id);
  }
}
