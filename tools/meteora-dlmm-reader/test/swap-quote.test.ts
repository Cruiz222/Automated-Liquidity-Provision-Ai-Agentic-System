import test from "node:test";
import assert from "node:assert/strict";
import {
  parseBinArrayCount,
  parseDirection,
  parseRawAmount,
  parseSlippageBps,
  serializeSwapQuote,
} from "../src/swap-quote.js";

const fixture = {
  poolAddress: "pool-address",
  direction: "x-to-y" as const,
  requestedAmountRaw: "1000000",
  tokenInAddress: "token-x",
  tokenOutAddress: "token-y",
  tokenInDecimals: 6,
  tokenOutDecimals: 9,
  slippageBps: 50,
  observedAt: 1_800_000_000,
  quote: {
    consumedInAmount: 1_000_000n,
    outAmount: 987_654_321n,
    fee: 1_000n,
    protocolFee: 100n,
    minOutAmount: 982_716_049n,
    priceImpact: "0.0125",
    endPrice: "1.2345",
    feeOnInput: true,
    binArraysPubkey: ["bin-array-1", "bin-array-2"],
  },
};

test("serializes SDK quote values without losing integer precision", () => {
  const result = serializeSwapQuote(fixture);

  assert.equal(result.schema, "meteora_dlmm_swap_quote_v1");
  assert.equal(result.amount_in_requested_raw, "1000000");
  assert.equal(result.amount_in_consumed_raw, "1000000");
  assert.equal(result.amount_out_raw, "987654321");
  assert.equal(result.fee_raw, "1000");
  assert.equal(result.protocol_fee_raw, "100");
  assert.equal(result.min_amount_out_raw, "982716049");
  assert.deepEqual(result.bin_array_addresses, [
    "bin-array-1",
    "bin-array-2",
  ]);
});

test("adds human-readable amounts and normalized exchange rate", () => {
  const result = serializeSwapQuote(fixture);

  assert.equal(result.amount_in_requested_human, "1");
  assert.equal(result.amount_in_consumed_human, "1");
  assert.equal(result.amount_out_human, "0.987654321");
  assert.equal(result.fee_human, "0.001");
  assert.equal(result.protocol_fee_human, "0.0001");
  assert.equal(result.min_amount_out_human, "0.982716049");
  assert.equal(result.fee_token_address, "token-x");
  assert.equal(result.fee_token_decimals, 6);
  assert.equal(result.effective_rate_out_per_in, "0.987654321");
});

test("converts raw amounts with different token decimal counts", () => {
  const result = serializeSwapQuote({
    ...fixture,
    requestedAmountRaw: "1000000",
    tokenInDecimals: 6,
    tokenOutDecimals: 9,
    quote: {
      ...fixture.quote,
      consumedInAmount: 1000000n,
      outAmount: 14033728n,
      fee: 368n,
      protocolFee: 40n,
      minOutAmount: 13963559n,
    },
  });

  assert.equal(result.amount_in_requested_human, "1");
  assert.equal(result.amount_out_human, "0.014033728");
  assert.equal(result.fee_human, "0.000368");
  assert.equal(result.protocol_fee_human, "0.00004");
  assert.equal(result.min_amount_out_human, "0.013963559");
  assert.equal(result.effective_rate_out_per_in, "0.014033728");
});

test("preserves very large SDK integer values", () => {
  const large = "1234567890123456789012345678901234567890";
  const result = serializeSwapQuote({
    ...fixture,
    quote: {
      ...fixture.quote,
      outAmount: { toString: () => large },
    },
  });

  assert.equal(result.amount_out_raw, large);
});

test("rejects quotes that do not consume the complete requested input", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      quote: {
        ...fixture.quote,
        consumedInAmount: 999999n,
      },
    }),
    /did not consume the full requested input amount/,
  );
});

test("accepts only positive integer raw input amounts", () => {
  assert.equal(parseRawAmount("100"), "100");
  assert.throws(() => parseRawAmount("0"), /greater than zero/);
  assert.throws(() => parseRawAmount("-1"), /positive integer/);
  assert.throws(() => parseRawAmount("1.5"), /positive integer/);
});

test("validates swap direction", () => {
  assert.equal(parseDirection("x-to-y"), "x-to-y");
  assert.equal(parseDirection("y-to-x"), "y-to-x");
  assert.throws(() => parseDirection("x-to-x"), /direction must be/);
});

test("validates slippage basis points", () => {
  assert.equal(parseSlippageBps("50"), 50);
  assert.equal(parseSlippageBps("0"), 0);
  assert.throws(() => parseSlippageBps("10000"), /0 to 9999/);
  assert.throws(() => parseSlippageBps("-1"), /0 to 9999/);
});

test("validates bin-array count", () => {
  assert.equal(parseBinArrayCount("4"), 4);
  assert.throws(() => parseBinArrayCount("0"), /1 to 32/);
  assert.throws(() => parseBinArrayCount("33"), /1 to 32/);
});

test("rejects malformed SDK raw amounts", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      quote: { ...fixture.quote, fee: "-1" },
    }),
    /invalid fee/,
  );
});

test("rejects invalid token decimals", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      tokenInDecimals: -1,
    }),
    /tokenInDecimals must be an integer/,
  );
});

test("normalizes ending bin price using X/Y token decimals", () => {
  const result = serializeSwapQuote({
    ...fixture,
    direction: "x-to-y",
    tokenInDecimals: 9,
    tokenOutDecimals: 6,
    tokenInAddress: "SOL",
    tokenOutAddress: "USDC",
    quote: {
      ...fixture.quote,
      endPrice: "0.07131333796517068537",
    },
  });

  assert.equal(result.end_price, "0.07131333796517068537");
  assert.equal(result.end_price_human, "71.31333796517068537");
  assert.equal(result.end_price_base_token_address, "SOL");
  assert.equal(result.end_price_quote_token_address, "USDC");
  assert.equal(result.end_price_unit, "quote_token_per_base_token");
});

test("ending bin price has the same X/Y denomination for reverse swaps", () => {
  const result = serializeSwapQuote({
    ...fixture,
    direction: "y-to-x",
    tokenInDecimals: 6,
    tokenOutDecimals: 9,
    tokenInAddress: "USDC",
    tokenOutAddress: "SOL",
    quote: {
      ...fixture.quote,
      endPrice: "0.07131333796517068537",
    },
  });

  assert.equal(result.end_price_human, "71.31333796517068537");
  assert.equal(result.end_price_base_token_address, "SOL");
  assert.equal(result.end_price_quote_token_address, "USDC");
});

test("adds non-protocol and total trading fee fields without double counting", () => {
  const result = serializeSwapQuote(fixture);

  assert.equal(result.non_protocol_fee_raw, "1000");
  assert.equal(result.protocol_fee_raw, "100");
  assert.equal(result.total_trading_fee_raw, "1100");
});


test("normalizes ending bin price exactly for small decimal values", () => {
  const result = serializeSwapQuote({
    ...fixture,
    tokenInDecimals: 6,
    tokenOutDecimals: 9,
    quote: {
      ...fixture.quote,
      endPrice: "1.2345",
    },
  });

  assert.equal(result.end_price_human, "0.0012345");
});


test("rejects zero output amounts", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      quote: { ...fixture.quote, outAmount: 0n },
    }),
    /output amount must be greater than zero/,
  );
});

test("rejects zero minimum output amounts", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      quote: { ...fixture.quote, minOutAmount: 0n },
    }),
    /minimum output must be greater than zero/,
  );
});

test("rejects minimum output greater than quoted output", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      quote: {
        ...fixture.quote,
        outAmount: 100n,
        minOutAmount: 101n,
      },
    }),
    /minimum output exceeds quoted output/,
  );
});

test("rejects input-denominated trading fees exceeding input", () => {
  assert.throws(
    () => serializeSwapQuote({
      ...fixture,
      quote: {
        ...fixture.quote,
        fee: 1_000_000n,
        protocolFee: 1n,
        feeOnInput: true,
      },
    }),
    /trading fees exceed the relevant token amount/,
  );
});

test("rejects invalid price impact values", () => {
  for (const priceImpact of ["NaN", "Infinity", "-1", "1e3", "invalid"]) {
    assert.throws(
      () => serializeSwapQuote({
        ...fixture,
        quote: { ...fixture.quote, priceImpact },
      }),
      /invalid price impact/,
    );
  }
});

test("rejects zero and invalid ending prices", () => {
  for (const endPrice of ["0", "-1", "NaN", "invalid"]) {
    assert.throws(
      () => serializeSwapQuote({
        ...fixture,
        quote: { ...fixture.quote, endPrice },
      }),
      /invalid end price/,
    );
  }
});

test("rejects invalid observation timestamps", () => {
  for (const observedAt of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.throws(
      () => serializeSwapQuote({
        ...fixture,
        observedAt,
      }),
      /finite positive timestamp/,
    );
  }
});

test("labels SDK price impact explicitly as a percentage", () => {
  const result = serializeSwapQuote(fixture);

  assert.equal(result.sdk_price_impact_percent, "0.0125");
  assert.equal("price_impact" in result, false);
});
