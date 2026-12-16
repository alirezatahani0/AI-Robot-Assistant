import dgram from "node:dgram";

const QUESTION = "EVE?";

export class RobotDiscovery {
  private socket: dgram.Socket | null = null;

  start(port: number, wsPort: number): Promise<number> {
    return new Promise((resolve, reject) => {
      const socket = dgram.createSocket({ type: "udp4", reuseAddr: true });
      socket.once("error", reject);
      socket.on("message", (msg, remote) => {
        if (msg.toString("utf8") !== QUESTION) return;
        socket.send(`EVE! ${wsPort}`, remote.port, remote.address);
      });
      socket.bind(port, "0.0.0.0", () => {
        socket.off("error", reject);
        socket.on("error", (err) => console.error(`Robot discovery: ${String(err)}`));
        this.socket = socket;
        resolve(socket.address().port);
      });
    });
  }

  close(): Promise<void> {
    const socket = this.socket;
    this.socket = null;
    if (!socket) return Promise.resolve();
    return new Promise((resolve) => socket.close(() => resolve()));
  }
}
