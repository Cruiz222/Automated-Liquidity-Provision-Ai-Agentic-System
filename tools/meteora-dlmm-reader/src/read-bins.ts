import { normalizeBinsSnapshot } from "./normalize.js";
import { DLMM } from "./meteora-sdk.js";
import { Connection, PublicKey } from "@solana/web3.js";

type ReaderInput = {
  poolAddress: string;
  binsLeft: number;
  binsRight: number;
};

function parsePositiveInteger(value: string, label: string): number {
  if (!/^\d+$/.test(value)) throw new Error(`${label} must be a non-negative integer`);
  const parsed = Number(value);
  if (!Number.isSafeInteger(parsed)) throw new Error(`${label} is outside the safe integer range`);
  return parsed;
}

function parseArgs(args: string[]): ReaderInput {
  if (args.length < 1 || args.length > 3) {
    throw new Error("Usage: npm run read-bins -- <POOL_ADDRESS> [BINS_LEFT=10] [BINS_RIGHT=10]");
  }
  return {
    poolAddress: args[0],
    binsLeft: parsePositiveInteger(args[1] ?? "10", "binsLeft"),
    binsRight: parsePositiveInteger(args[2] ?? "10", "binsRight"),
  };
}

async function main(): Promise<void> {
  const { poolAddress, binsLeft, binsRight } = parseArgs(process.argv.slice(2));
  const rpcUrl = process.env.SOLANA_RPC_URL;
  if (!rpcUrl) throw new Error("SOLANA_RPC_URL environment variable is required");

  const connection = new Connection(rpcUrl, "confirmed");
  const poolKey = new PublicKey(poolAddress);
  const pool = await DLMM.create(connection, poolKey, { cluster: "mainnet-beta" });
  const result = await pool.getBinsAroundActiveBin(binsLeft, binsRight);

  const tokenX = pool.tokenX;
  const tokenY = pool.tokenY;
  const snapshot = normalizeBinsSnapshot({
    poolId: pool.pubkey.toBase58(),
    tokenXAddress: tokenX.publicKey.toBase58(),
    tokenYAddress: tokenY.publicKey.toBase58(),
    tokenXDecimals: tokenX.mint.decimals,
    tokenYDecimals: tokenY.mint.decimals,
    activeBinId: result.activeBin,
    binStepBps: pool.lbPair.binStep,
    bins: result.bins,
    observedAt: Date.now() / 1000,
  });

  // stdout is reserved for machine-readable JSON; diagnostics go to stderr.
  process.stdout.write(`${JSON.stringify(snapshot)}\n`);
}

main().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  process.stderr.write(`DLMM reader error: ${message}\n`);
  process.exitCode = 1;
});

