import test from "node:test";
import assert from "node:assert/strict";
import { normalizeBinsSnapshot } from "../src/normalize.js";

const fixture = {
  poolId: "pool-address",
  tokenXAddress: "token-x",
  tokenYAddress: "token-y",
  tokenXDecimals: 6,
  tokenYDecimals: 9,
  activeBinId: 12,
  binStepBps: 25,
  observedAt: 1_800_000_000,
  bins: [
    { binId: 13, pricePerToken: "1.25", xAmount: "1000", yAmount: "2000", supply: "3000" },
    { binId: 11, pricePerToken: "1.20", xAmount: "4000", yAmount: "5000", supply: "6000" },
  ],
};

test("normalizes bin records to Python snapshot field names and sorts", () => {
  const normalized = normalizeBinsSnapshot(fixture) as any;
  assert.equal(normalized.active_bin_id, 12);
  assert.deepEqual(normalized.bins.map((bin: any) => bin.bin_id), [11, 13]);
  assert.equal(normalized.bins[0].amount_x_raw, "4000");
  assert.equal(normalized.bins[1].price_y_per_x, 1.25);
});

test("rejects empty bins and invalid raw amounts", () => {
  assert.throws(() => normalizeBinsSnapshot({ ...fixture, bins: [] }), /empty bin window/);
  assert.throws(() => normalizeBinsSnapshot({ ...fixture, bins: [{ ...fixture.bins[0], xAmount: "-1" }] }), /unsigned integer/);
});

test("rejects duplicate bin IDs", () => {
  assert.throws(() => normalizeBinsSnapshot({ ...fixture, bins: [fixture.bins[0], fixture.bins[0]] }), /duplicate bin IDs/);
});

test("preserves large BN-style raw amounts exactly", () => {
  const largeAmount = "1234567890123456789012345678901234567890";
  const bnLike = {
    toString(radix?: number): string {
      assert.equal(radix, 10);
      return largeAmount;
    },
  };

  const normalized = normalizeBinsSnapshot({
    ...fixture,
    bins: [{ ...fixture.bins[0], xAmount: bnLike, yAmount: 42n, supply: bnLike }],
  }) as {
    bins: Array<{
      amount_x_raw: string;
      amount_y_raw: string;
      liquidity_supply_raw: string;
    }>;
  };

  assert.equal(normalized.bins[0].amount_x_raw, largeAmount);
  assert.equal(normalized.bins[0].amount_y_raw, "42");
  assert.equal(normalized.bins[0].liquidity_supply_raw, largeAmount);
});

test("rejects unsafe JavaScript numbers for raw amounts", () => {
  assert.throws(
    () => normalizeBinsSnapshot({
      ...fixture,
      bins: [{ ...fixture.bins[0], xAmount: Number.MAX_SAFE_INTEGER + 1 }],
    }),
    /safe non-negative integer/,
  );
});

