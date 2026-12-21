import {
  HocuspocusProvider,
  HocuspocusProviderWebsocket,
} from "@hocuspocus/provider";
import type * as Y from "yjs";

type ProviderConfig = ConstructorParameters<typeof HocuspocusProvider>[0];
type ProviderHandlers = Pick<
  ProviderConfig,
  "onSynced" | "onStatus" | "onAuthenticationFailed" | "onStateless"
>;

export interface CollaborativeProviderOptions extends ProviderHandlers {
  url: string;
  room: string;
  token: string;
  document: Y.Doc;
}

/**
 * Create the Hocuspocus provider with a single managed WebSocket.
 *
 * @hocuspocus/provider 4.11 calls `connect()` twice when given a `url` (once
 * from the websocket constructor and again from `attach()` while the socket
 * is still connecting). The second call closes the first socket, which makes
 * the server load and seed the document twice and corrupts collaborative
 * content. Creating the websocket with `autoConnect: false`, attaching the
 * provider first and connecting once avoids that race.
 */
export function createCollaborativeProvider({
  url,
  room,
  token,
  document,
  onSynced,
  onStatus,
  onAuthenticationFailed,
  onStateless,
}: CollaborativeProviderOptions): {
  provider: HocuspocusProvider;
  websocketProvider: HocuspocusProviderWebsocket;
} {
  const websocketProvider = new HocuspocusProviderWebsocket({
    url,
    autoConnect: false,
  });
  const provider = new HocuspocusProvider({
    websocketProvider,
    name: room,
    document,
    token,
    onSynced,
    onStatus,
    onAuthenticationFailed,
    onStateless,
  });
  provider.attach();
  void websocketProvider.connect();
  return { provider, websocketProvider };
}
