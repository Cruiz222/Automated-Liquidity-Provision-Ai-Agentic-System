import { Connection, PublicKey } from "@solana/web3.js";
import { createBN, DLMM } from "./meteora-sdk.js";
import {
  parseBinArrayCount,
  parseDirection,
  parseRawAmount,
  parseSlippageBps,
  serializeSwapQuote,
} from "./swap-quote.js";

function usage(): never {
  throw new Error(
    "Usage: npm run quote-swap -- <POOL_ADDRESS> <x-to-y|y-to-x> <AMOUNT_IN_RAW> [SLIPPAGE_BPS=50] [BIN_ARRAY_COUNT=4]",
  );
}

async function main(): Promise<void> {
  const args = process.argv.slice(2);
  if (args.length < 3 || args.length > 5) usage();

  const [poolAddress, rawDirection, rawAmount] = args;
  if (!poolAddress || !rawDirection || !rawAmount) usage();

  const direction = parseDirection(rawDirection);
  const amountInRaw = parseRawAmount(rawAmount);
  const slippageBps = parseSlippageBps(args[3] ?? "50");
  const binArrayCount = parseBinArrayCount(args[4] ?? "4");

  const rpcUrl = process.env.SOLANA_RPC_URL;
  if (!rpcUrl) {
    throw new Error("SOLANA_RPC_URL environment variable is required");
  }

  const connection = new Connection(rpcUrl, "confirmed");
  const poolKey = new PublicKey(poolAddress);
  const pool = await DLMM.create(connection, poolKey, {
    cluster: "mainnet-beta",
  });

  // Meteora defines swapForY=true as token X -> token Y.
  const swapForY = direction === "x-to-y";
  const binArrays = await pool.getBinArrayForSwap(
    swapForY,
    binArrayCount,
  );

  if (binArrays.length === 0) {
    throw new Error("Meteora SDK returned no bin arrays for this swap");
  }

  // isPartialFill=false: do not silently quote a partial input amount.
  const quote = pool.swapQuote(
    createBN(amountInRaw),
    swapForY,
    createBN(String(slippageBps)),
    binArrays,
    false,
  );

  const tokenIn = swapForY ? pool.tokenX : pool.tokenY;
  const tokenOut = swapForY ? pool.tokenY : pool.tokenX;

  const result = serializeSwapQuote({
    poolAddress: pool.pubkey.toBase58(),
    direction,
    requestedAmountRaw: amountInRaw,
    tokenInAddress: tokenIn.publicKey.toBase58(),
    tokenOutAddress: tokenOut.publicKey.toBase58(),
    tokenInDecimals: tokenIn.mint.decimals,
    tokenOutDecimals: tokenOut.mint.decimals,
    slippageBps,
    observedAt: Date.now() / 1000,
    quote,
  });

  // stdout is reserved for machine-readable JSON.
  process.stdout.write(`${JSON.stringify(result)}\n`);
}

main().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  process.stderr.write(`DLMM quote reader error: ${message}\n`);
  process.exitCode = 1;
});
