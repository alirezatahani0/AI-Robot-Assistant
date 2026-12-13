import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { createServer, type Server } from "node:https";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const CERT_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "executor", "certs");
const KEY_PATH = join(CERT_DIR, "key.pem");
const CERT_PATH = join(CERT_DIR, "cert.pem");

export function executorCertPath(): string {
  ensureExecutorCert();
  return CERT_PATH;
}

export function ensureExecutorCert(): void {
  if (existsSync(KEY_PATH) && existsSync(CERT_PATH)) return;
  mkdirSync(CERT_DIR, { recursive: true });
  execFileSync(
    "openssl",
    [
      "req",
      "-x509",
      "-newkey",
      "rsa:2048",
      "-nodes",
      "-keyout",
      KEY_PATH,
      "-out",
      CERT_PATH,
      "-days",
      "825",
      "-subj",
      "/CN=localhost",
      "-addext",
      "subjectAltName=DNS:localhost,IP:127.0.0.1",
    ],
    { stdio: "ignore" },
  );
}

export function createExecutorTlsServer(): Server {
  ensureExecutorCert();
  return createServer({
    key: readFileSync(KEY_PATH),
    cert: readFileSync(CERT_PATH),
  });
}
