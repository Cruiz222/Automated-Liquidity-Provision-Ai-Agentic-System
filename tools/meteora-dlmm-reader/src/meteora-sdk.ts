import { createRequire } from "node:module";
import type { Connection, PublicKey } from "@solana/web3.js";

type MeteoraBin = {
  binId: number;
  pricePerToken?: unknown;
  price?: unknown;
  xAmount: unknown;
  yAmount: unknown;
  supply?: unknown;
};

type MeteoraPool = {
  pubkey: PublicKey;
  tokenX: {
    publicKey: PublicKey;
    mint: {
      decimals: number;
    };
  };
  tokenY: {
    publicKey: PublicKey;
    mint: {
      decimals: number;
    };
  };
  lbPair: {
    binStep: number;
  };
  getBinsAroundActiveBin(
    left: number,
    right: number,
  ): Promise<{
    activeBin: number;
    bins: MeteoraBin[];
  }>;
};

type MeteoraSdkRuntime = {
  create(
    connection: Connection,
    poolAddress: PublicKey,
    options?: { cluster?: string },
  ): Promise<MeteoraPool>;
};

const require = createRequire(import.meta.url);

const sdkRuntime: unknown = require("@meteora-ag/dlmm");

function loadSdk(): MeteoraSdkRuntime {
  if (typeof sdkRuntime !== "function") {
    throw new Error("Meteora SDK CommonJS export is not a constructor");
  }

  const runtime = sdkRuntime as unknown as {
    create?: unknown;
  };

  if (typeof runtime.create !== "function") {
    throw new Error("Meteora SDK is missing its static create() method");
  }

  return sdkRuntime as unknown as MeteoraSdkRuntime;
}

export const DLMM = loadSdk();
