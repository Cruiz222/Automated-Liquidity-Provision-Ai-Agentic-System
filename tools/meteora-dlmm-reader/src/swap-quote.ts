export type SwapDirection = "x-to-y" | "y-to-x";

export type SwapQuoteLike = {
  consumedInAmount: unknown;
  outAmount: unknown;
  fee: unknown;
  protocolFee: unknown;
  minOutAmount: unknown;
  priceImpact: unknown;
  binArraysPubkey: unknown[];
  endPrice: unknown;
  feeOnInput: boolean;
};

function sdkValueToString(value: unknown, label: string): string {
  if (
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "bigint"
  ) {
    return String(value);
  }

  if (
    value !== null &&
    typeof value === "object" &&
    typeof (value as { toString?: unknown }).toString === "function"
  ) {
    return (value as { toString(): string }).toString();
  }

  throw new Error(`SDK returned an invalid ${label}`);
}

function rawAmount(value: unknown, label: string): string {
  const result = sdkValueToString(value, label);
  if (!/^\d+$/.test(result)) {
    throw new Error(`SDK returned an invalid ${label}`);
  }
  return result;
}

function validatePositiveDecimal(value: unknown, label: string): string {
  const result = sdkValueToString(value, label);

  if (
    !/^\d+(?:\.\d+)?$/.test(result) ||
    !Number.isFinite(Number(result)) ||
    Number(result) <= 0
  ) {
    throw new Error(`SDK returned an invalid ${label}`);
  }

  return result;
}

function publicKeyString(value: unknown): string {
  if (
    value !== null &&
    typeof value === "object" &&
    typeof (value as { toBase58?: unknown }).toBase58 === "function"
  ) {
    return (value as { toBase58(): string }).toBase58();
  }

  return sdkValueToString(value, "bin-array public key");
}

function validateDecimals(value: number, label: string): number {
  if (!Number.isSafeInteger(value) || value < 0 || value > 255) {
    throw new Error(`${label} must be an integer from 0 to 255`);
  }

  return value;
}

/**
 * Converts a raw token amount into a decimal string without floating point.
 * Trailing fractional zeroes are removed.
 */
function formatRawAmount(value: string, decimals: number): string {
  const validated = rawAmount(value, "human-readable amount");
  validateDecimals(decimals, "token decimals");

  if (decimals === 0) {
    return validated;
  }

  const scale = 10n ** BigInt(decimals);
  const amount = BigInt(validated);
  const whole = amount / scale;
  const fraction = (amount % scale)
    .toString()
    .padStart(decimals, "0")
    .replace(/0+$/, "");

  return fraction.length > 0 ? `${whole}.${fraction}` : whole.toString();
}

/**
 * Computes output-token units per input-token unit using integer arithmetic.
 * The result is rounded down to 24 decimal places.
 */
function calculateRate(
  amountInRaw: string,
  amountOutRaw: string,
  inputDecimals: number,
  outputDecimals: number,
): string {
  const input = BigInt(amountInRaw);
  const output = BigInt(amountOutRaw);

  if (input === 0n) {
    throw new Error("Cannot calculate exchange rate for zero input");
  }

  const precision = 24n;
  const scale = 10n ** precision;

  const numerator =
    output *
    (10n ** BigInt(inputDecimals)) *
    scale;

  const denominator =
    input *
    (10n ** BigInt(outputDecimals));

  const scaledRate = numerator / denominator;
  const whole = scaledRate / scale;
  const fraction = (scaledRate % scale)
    .toString()
    .padStart(Number(precision), "0")
    .replace(/0+$/, "");

  return fraction.length > 0
    ? `${whole}.${fraction}`
    : whole.toString();
}

export function parseRawAmount(value: string): string {
  if (!/^\d+$/.test(value)) {
    throw new Error("amountInRaw must be a positive integer string");
  }

  if (BigInt(value) <= 0n) {
    throw new Error("amountInRaw must be greater than zero");
  }

  return value;
}

export function parseSlippageBps(value: string): number {
  if (!/^\d+$/.test(value)) {
    throw new Error("slippageBps must be an integer from 0 to 9999");
  }

  const parsed = Number(value);
  if (!Number.isSafeInteger(parsed) || parsed > 9999) {
    throw new Error("slippageBps must be an integer from 0 to 9999");
  }

  return parsed;
}

export function parseBinArrayCount(value: string): number {
  if (!/^\d+$/.test(value)) {
    throw new Error("binArrayCount must be an integer from 1 to 32");
  }

  const parsed = Number(value);
  if (!Number.isSafeInteger(parsed) || parsed < 1 || parsed > 32) {
    throw new Error("binArrayCount must be an integer from 1 to 32");
  }

  return parsed;
}

export function parseDirection(value: string): SwapDirection {
  if (value !== "x-to-y" && value !== "y-to-x") {
    throw new Error("direction must be x-to-y or y-to-x");
  }

  return value;
}

/**
 * Scales a decimal string by an exact power of ten without floating point.
 * Positive shifts move the decimal point right; negative shifts move it left.
 */
function scaleDecimalByPowerOfTen(value: string, shift: number): string {
  if (!/^\d+(?:\.\d+)?$/.test(value)) {
    throw new Error("SDK returned an invalid end price");
  }

  if (!Number.isSafeInteger(shift)) {
    throw new Error("Invalid end-price decimal shift");
  }

  const [whole, fraction = ""] = value.split(".");
  let digits = whole + fraction;
  let point = whole.length + shift;

  if (point <= 0) {
    digits = "0".repeat(-point) + digits;
    point = 0;
  } else if (point >= digits.length) {
    digits = digits + "0".repeat(point - digits.length);
    point = digits.length;
  }

  let result = point === 0
    ? `0.${digits}`
    : point === digits.length
      ? digits
      : `${digits.slice(0, point)}.${digits.slice(point)}`;

  if (result.includes(".")) {
    result = result.replace(/0+$/, "").replace(/\.$/, "");
  }

  const [resultWhole, resultFraction = ""] = result.split(".");
  const normalizedWhole = resultWhole.replace(/^0+(?=\d)/, "");

  return resultFraction.length > 0
    ? `${normalizedWhole}.${resultFraction}`
    : normalizedWhole;
}

export function serializeSwapQuote(input: {
  poolAddress: string;
  direction: SwapDirection;
  requestedAmountRaw: string;
  tokenInAddress: string;
  tokenOutAddress: string;
  tokenInDecimals: number;
  tokenOutDecimals: number;
  slippageBps: number;
  observedAt: number;
  quote: SwapQuoteLike;
}) {
  const { quote } = input;

  if (typeof quote.feeOnInput !== "boolean") {
    throw new Error("SDK returned an invalid feeOnInput value");
  }

  if (!Array.isArray(quote.binArraysPubkey)) {
    throw new Error("SDK returned invalid bin-array addresses");
  }

  const requested = parseRawAmount(input.requestedAmountRaw);
  const consumed = rawAmount(
    quote.consumedInAmount,
    "consumed input amount",
  );
  const output = rawAmount(quote.outAmount, "output amount");
  const fee = rawAmount(quote.fee, "fee");
  const protocolFee = rawAmount(quote.protocolFee, "protocol fee");
  const minimumOutput = rawAmount(
    quote.minOutAmount,
    "minimum output amount",
  );

  if (BigInt(output) <= 0n) {
    throw new Error("SDK quote output amount must be greater than zero");
  }

  if (BigInt(minimumOutput) <= 0n) {
    throw new Error("SDK quote minimum output must be greater than zero");
  }

  if (BigInt(minimumOutput) > BigInt(output)) {
    throw new Error("SDK quote minimum output exceeds quoted output");
  }

  const totalTradingFee = (
    BigInt(fee) + BigInt(protocolFee)
  ).toString();

  const feeAmountLimit = quote.feeOnInput
    ? BigInt(requested)
    : BigInt(output);

  if (BigInt(totalTradingFee) > feeAmountLimit) {
    throw new Error("SDK quote trading fees exceed the relevant token amount");
  }

  parseSlippageBps(String(input.slippageBps));

  if (!Number.isFinite(input.observedAt) || input.observedAt <= 0) {
    throw new Error("observedAt must be a finite positive timestamp");
  }

  const priceImpactRaw = sdkValueToString(
    quote.priceImpact,
    "price impact",
  );

  if (
    !/^\d+(?:\.\d+)?$/.test(priceImpactRaw) ||
    !Number.isFinite(Number(priceImpactRaw))
  ) {
    throw new Error("SDK returned an invalid price impact");
  }

  if (BigInt(consumed) !== BigInt(requested)) {
    throw new Error(
      "SDK quote did not consume the full requested input amount",
    );
  }

  const inputDecimals = validateDecimals(
    input.tokenInDecimals,
    "tokenInDecimals",
  );
  const outputDecimals = validateDecimals(
    input.tokenOutDecimals,
    "tokenOutDecimals",
  );

  const feeDecimals = quote.feeOnInput
    ? inputDecimals
    : outputDecimals;

  const feeTokenAddress = quote.feeOnInput
    ? input.tokenInAddress
    : input.tokenOutAddress;

  // Recover pool X/Y decimal orientation from the swap direction.
  // The SDK endPrice is raw bin price; human price is quote-token units
  // per base-token unit (token Y per token X).
  const tokenXDecimals = input.direction === "x-to-y"
    ? inputDecimals
    : outputDecimals;
  const tokenYDecimals = input.direction === "x-to-y"
    ? outputDecimals
    : inputDecimals;

  const endPriceRaw = validatePositiveDecimal(
    quote.endPrice,
    "end price",
  );

  const endPriceHuman = scaleDecimalByPowerOfTen(
    endPriceRaw,
    tokenXDecimals - tokenYDecimals,
  );


  return {
    schema: "meteora_dlmm_swap_quote_v1",
    source: "meteora_dlmm_sdk",
    pool_address: input.poolAddress,
    direction: input.direction,
    token_in_address: input.tokenInAddress,
    token_out_address: input.tokenOutAddress,
    token_in_decimals: inputDecimals,
    token_out_decimals: outputDecimals,

    amount_in_requested_raw: requested,
    amount_in_consumed_raw: consumed,
    amount_out_raw: output,
    fee_raw: fee,
    protocol_fee_raw: protocolFee,
    min_amount_out_raw: minimumOutput,

    amount_in_requested_human: formatRawAmount(
      requested,
      inputDecimals,
    ),
    amount_in_consumed_human: formatRawAmount(
      consumed,
      inputDecimals,
    ),
    amount_out_human: formatRawAmount(
      output,
      outputDecimals,
    ),
    fee_human: formatRawAmount(fee, feeDecimals),
    protocol_fee_human: formatRawAmount(
      protocolFee,
      feeDecimals,
    ),
    min_amount_out_human: formatRawAmount(
      minimumOutput,
      outputDecimals,
    ),

    fee_token_address: feeTokenAddress,
    fee_token_decimals: feeDecimals,

    effective_rate_out_per_in: calculateRate(
      consumed,
      output,
      inputDecimals,
      outputDecimals,
    ),

    slippage_bps: input.slippageBps,
    sdk_price_impact_percent: priceImpactRaw,
    end_price: endPriceRaw,
    end_price_human: endPriceHuman,
    end_price_base_token_address: input.direction === "x-to-y"
      ? input.tokenInAddress
      : input.tokenOutAddress,
    end_price_quote_token_address: input.direction === "x-to-y"
      ? input.tokenOutAddress
      : input.tokenInAddress,
    end_price_unit: "quote_token_per_base_token",

    non_protocol_fee_raw: fee,
    total_trading_fee_raw: totalTradingFee,
    fee_on_input: quote.feeOnInput,
    bin_array_addresses: quote.binArraysPubkey.map(
      publicKeyString,
    ),
    observed_at: input.observedAt,
  };
}
