type RawBin = {
  binId: number;
  pricePerToken?: unknown;
  price?: unknown;
  xAmount: unknown;
  yAmount: unknown;
  supply?: unknown;
};

function rawInteger(value: RawBin["xAmount"], field: string): string {
  let text: string;

  if (typeof value === "string") {
    text = value;
  } else if (typeof value === "bigint") {
    if (value < 0n) throw new Error(`${field} must be an unsigned integer`);
    text = value.toString(10);
  } else if (typeof value === "number") {
    if (!Number.isSafeInteger(value) || value < 0) {
      throw new Error(`${field} must be a safe non-negative integer`);
    }
    text = String(value);
  } else if (typeof value === "object" && value !== null) {
    const candidate = value as { toString?: (radix?: number) => string };
    if (typeof candidate.toString !== "function") {
      throw new Error(`${field} must be an unsigned integer string or BN value`);
    }
    text = candidate.toString(10);
  } else {
    throw new Error(`${field} must be an unsigned integer string or BN value`);
  }

  if (!/^\d+$/.test(text)) {
    throw new Error(`${field} must be an unsigned integer string`);
  }
  return text;
}

function finitePositive(value: unknown, field: string): number {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) throw new Error(`${field} must be positive and finite`);
  return number;
}

export function normalizeBinsSnapshot(input: {
  poolId: string;
  tokenXAddress: string;
  tokenYAddress: string;
  tokenXDecimals: number;
  tokenYDecimals: number;
  activeBinId: number;
  binStepBps: number;
  bins: RawBin[];
  observedAt: number;
}): Record<string, unknown> {
  const bins = input.bins.map((bin) => ({
    bin_id: bin.binId,
    price_y_per_x: finitePositive(bin.pricePerToken ?? bin.price, "bin price"),
    amount_x_raw: rawInteger(bin.xAmount, "xAmount"),
    amount_y_raw: rawInteger(bin.yAmount, "yAmount"),
    liquidity_supply_raw: bin.supply == null ? null : rawInteger(bin.supply, "supply"),
  })).sort((a, b) => a.bin_id - b.bin_id);

  if (!bins.length) throw new Error("SDK returned an empty bin window");
  for (let i = 1; i < bins.length; i++) {
    if (bins[i - 1].bin_id === bins[i].bin_id) throw new Error("SDK returned duplicate bin IDs");
  }
  if (!Number.isSafeInteger(input.activeBinId)) throw new Error("activeBinId is invalid");
  if (!Number.isSafeInteger(input.binStepBps) || input.binStepBps <= 0) throw new Error("binStepBps is invalid");
  if (!Number.isSafeInteger(input.tokenXDecimals) || input.tokenXDecimals < 0 || input.tokenXDecimals > 255) throw new Error("token X decimals are invalid");
  if (!Number.isSafeInteger(input.tokenYDecimals) || input.tokenYDecimals < 0 || input.tokenYDecimals > 255) throw new Error("token Y decimals are invalid");

  return {
    pool_id: input.poolId,
    token_x_address: input.tokenXAddress,
    token_y_address: input.tokenYAddress,
    token_x_decimals: input.tokenXDecimals,
    token_y_decimals: input.tokenYDecimals,
    active_bin_id: input.activeBinId,
    bin_step_bps: input.binStepBps,
    bins,
    observed_at: input.observedAt,
    source: "meteora-sdk-solana-rpc",
  };
}

