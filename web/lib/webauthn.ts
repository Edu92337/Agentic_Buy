/**
 * Passkeys (WebAuthn) via @simplewebauthn/browser.
 *
 * Aprovação de compra: o backend devolve opções cujo `challenge` = bytes(intent_hash).
 * Antes de chamar o autenticador, o cliente confere que o challenge é exatamente o hash do intent
 * exibido no resumo — se não for, recusa (o usuário nunca assina algo diferente do que viu).
 */
import {
  WebAuthnError,
  base64URLStringToBuffer,
  browserSupportsWebAuthn,
  startAuthentication,
  startRegistration,
  type AuthenticationResponseJSON,
  type PublicKeyCredentialCreationOptionsJSON,
  type PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";
import { MOCK, api } from "@/lib/api";

export const supportsPasskeys = () => MOCK || (typeof window !== "undefined" && browserSupportsWebAuthn());

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function hexToBytes(hex: string): Uint8Array {
  if (!/^[0-9a-f]*$/i.test(hex) || hex.length % 2) throw new Error("hex inválido");
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

export function bytesToHex(buf: ArrayBuffer | Uint8Array): string {
  return Array.from(buf instanceof Uint8Array ? buf : new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Mensagens amigáveis para erros do autenticador. */
export function passkeyError(err: unknown): string {
  const name = err instanceof WebAuthnError ? (err.cause as Error | undefined)?.name ?? err.name : (err as Error)?.name;
  switch (name) {
    case "NotAllowedError":
      return "A passkey foi cancelada ou expirou. Tente de novo.";
    case "InvalidStateError":
      return "Este dispositivo já tem uma passkey para esta conta.";
    case "SecurityError":
      return "Origem não permitida para passkeys (use https ou localhost).";
    case "AbortError":
      return "Operação cancelada.";
    default:
      return err instanceof Error && err.message ? err.message : "Falha na passkey.";
  }
}

export async function registerPasskey(email: string): Promise<void> {
  if (MOCK) {
    await api.registerOptions(email);
    await sleep(900);
    await api.registerVerify({ id: "mock", type: "public-key" });
    return;
  }
  const optionsJSON = await api.registerOptions<PublicKeyCredentialCreationOptionsJSON>(email);
  const credential = await startRegistration({ optionsJSON });
  await api.registerVerify(credential);
}

export async function loginWithPasskey(email?: string): Promise<void> {
  if (MOCK) {
    await api.loginOptions(email);
    await sleep(900);
    await api.loginVerify({ id: "mock", type: "public-key" });
    return;
  }
  const optionsJSON = await api.loginOptions<PublicKeyCredentialRequestOptionsJSON>(email);
  const credential = await startAuthentication({ optionsJSON });
  await api.loginVerify(credential);
}

/** Step-up: asserção recente (< 5 min) exigida por PUT /policies (POST /auth/stepup/options|verify). */
export async function stepUp(): Promise<void> {
  if (MOCK) {
    await api.stepUpOptions();
    await sleep(900);
    await api.stepUpVerify({ id: "mock", type: "public-key" });
    return;
  }
  const optionsJSON = await api.stepUpOptions<PublicKeyCredentialRequestOptionsJSON>();
  const credential = await startAuthentication({ optionsJSON });
  await api.stepUpVerify(credential);
}

export class ChallengeMismatchError extends Error {
  constructor() {
    super("O desafio recebido não corresponde ao hash do intent exibido. Aprovação recusada por segurança.");
    this.name = "ChallengeMismatchError";
  }
}

/** Assina o intent: confere challenge == intent_hash e pede a passkey. Devolve a asserção. */
export async function signIntent(intentId: string, intentHash: string): Promise<AuthenticationResponseJSON> {
  const optionsJSON = await api.approvalOptions<PublicKeyCredentialRequestOptionsJSON>(intentId);
  const challengeHex = bytesToHex(base64URLStringToBuffer(optionsJSON.challenge));
  if (challengeHex !== intentHash.toLowerCase()) throw new ChallengeMismatchError();
  if (MOCK) {
    await sleep(1100);
    return {
      id: "mock",
      rawId: "mock",
      type: "public-key",
      clientExtensionResults: {},
      response: { clientDataJSON: "", authenticatorData: "", signature: "" },
    };
  }
  return startAuthentication({ optionsJSON: { ...optionsJSON, userVerification: "required" } });
}
