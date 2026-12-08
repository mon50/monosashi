import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { setPrice, clearPriceOverrides } from "../src/booking/price.ts";
import { getBookingView } from "../src/api/bookings.ts";
import { reset, addBooking } from "./helpers.ts";

beforeEach(() => { reset(); clearPriceOverrides(); });

test("直した代金が画面に出る", () => {
  addBooking({ price: 10000 });
  setPrice("b1", 8000);
  assert.equal(getBookingView("b1")?.price, 8000);
});
