let _send: ((text: string) => void) | null = null;

export function bindCommandSender(send: ((text: string) => void) | null): void {
  _send = send;
}

let _say: ((text: string) => void) | null = null;

export function bindMessageSender(send: ((text: string) => void) | null): void {
  _say = send;
}

export function sendUserMessage(text: string): void {
  if (_say) {
    _say(text);
  } else {
    console.warn("[commandBus] чат не привязан — сообщение не отправлено");
  }
}

export function sendCommand(text: string): void {
  if (_send) {
    _send(text);
  } else {
    console.warn(`[commandBus] sender не привязан — команда «${text}» не отправлена`);
  }
}
