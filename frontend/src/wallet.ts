import { BrowserProvider, Wallet, type Eip1193Provider } from "ethers";

/** Something that can prove control of an address by signing the challenge text. */
export interface LabSigner { address: string; sign(message: string): Promise<string> }

/** A throwaway wallet that exists only in this page's memory. It never holds value and is lost on reload. */
export function temporaryWallet(): LabSigner {
  const w = Wallet.createRandom();
  return { address: w.address, sign: (m) => w.signMessage(m) };
}

export const hasBrowserWallet = () => "ethereum" in window;

/** A browser extension wallet. Only an address and one text signature are requested, never a transaction. */
export async function browserWallet(): Promise<LabSigner> {
  const injected = (window as unknown as { ethereum?: Eip1193Provider }).ethereum;
  if (!injected) throw new Error("No browser wallet found.");
  const signer = await new BrowserProvider(injected).getSigner();
  return { address: await signer.getAddress(), sign: (m) => signer.signMessage(m) };
}

/**
 * The page checks the challenge before it is signed: it must name this wallet, this investor and the lab chain.
 * A changed text (for example one that authorises something else) is refused instead of signed blindly.
 */
export function checkChallenge(message: string, wallet: string, investorId: string, nonce: string): void {
  const expected =
    "RWA Security Lab (SIMULATION, no legal effect)\n" +
    `Link wallet ${wallet.toLowerCase()} to investor ${investorId}.\n` +
    `Chain: 31337\nNonce: ${nonce}`;
  if (message !== expected) throw new Error("The text to sign is not what this page expects. Nothing was signed.");
}
