import assert from "node:assert/strict";
import { LatencyMeter, MetricBoard } from "./static/telemetry.js";

const QUIET = 0.001;
const SPEECH = 0.5;

function settled() {
  const meter = new LatencyMeter();
  meter.onChunk(QUIET, false, 0);
  return meter;
}

function testResponseLatencyIsMeasuredFromLastLoudChunk() {
  const meter = settled();
  meter.onChunk(SPEECH, false, 1000);
  meter.onChunk(SPEECH, false, 1064);
  assert.equal(meter.onAgentAudio(false, 1964), 900);
  assert.equal(meter.onAgentAudio(false, 2000), null);
}

function testChunksOfAReplyAlreadyPlayingAreNotAResponse() {
  const meter = settled();
  meter.onChunk(SPEECH, false, 1000);
  assert.equal(meter.onAgentAudio(true, 1050), null);
  assert.equal(meter.onAgentAudio(false, 1900), 900);
}

function testBargeInThenReplyAreMeasuredSeparately() {
  const meter = settled();
  meter.onChunk(SPEECH, true, 5000);
  assert.equal(meter.onAgentAudio(true, 5050), null);
  assert.equal(meter.onInterrupted(5300), 300);
  assert.equal(meter.onAgentAudio(false, 5800), 800);
}

function testBargeInIsDiscardedWhenTheAgentStoppedOnItsOwn() {
  const meter = settled();
  meter.onChunk(SPEECH, true, 0);
  meter.onChunk(QUIET, false, 1000);
  assert.equal(meter.onInterrupted(35000), null);
}

function testImplausiblyLateInterruptionIsNotRecorded() {
  const meter = settled();
  meter.onChunk(SPEECH, true, 0);
  meter.onChunk(SPEECH, true, 100);
  assert.equal(meter.onInterrupted(35000), null);
}

function testSteadyNoiseIsNotSpeechAndSnrIsMeasuredAgainstTheFloor() {
  const meter = new LatencyMeter();
  for (let i = 0; i < 20; i++) meter.onChunk(0.05, false, i * 64);
  assert.equal(meter.snrDb, null);
  meter.onChunk(SPEECH, false, 2000);
  assert.equal(meter.snrDb, 20);
  assert.equal(meter.ambientDbfs, -26);
}

function testMetricBoardReportsRunningMedian() {
  const board = new MetricBoard();
  board.record("ttfa", 900.4);
  board.record("ttfa", 1500);
  assert.deepEqual(board.record("ttfa", 1100), { last: 1100, median: 1100, count: 3 });
  assert.equal(board.record("barge", 280).count, 1);
}

[
  testResponseLatencyIsMeasuredFromLastLoudChunk,
  testChunksOfAReplyAlreadyPlayingAreNotAResponse,
  testBargeInThenReplyAreMeasuredSeparately,
  testBargeInIsDiscardedWhenTheAgentStoppedOnItsOwn,
  testImplausiblyLateInterruptionIsNotRecorded,
  testSteadyNoiseIsNotSpeechAndSnrIsMeasuredAgainstTheFloor,
  testMetricBoardReportsRunningMedian,
].forEach((test) => test());
console.log("telemetry OK");
