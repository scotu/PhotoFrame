import assert from 'node:assert/strict';
import { inflateSync } from 'node:zlib';
import { encodeIndexedPng } from '../html/eink.js';

// Odd width catches accidental reuse of the padding nibble across rows.
const image = await encodeIndexedPng([0, 1, 2, 4, 5, 6], 3, 2);
const bytes = Buffer.from(await image.arrayBuffer());
assert.equal(bytes.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
const chunks = {};
for (let offset = 8; offset < bytes.length;) {
    const length = bytes.readUInt32BE(offset);
    const type = bytes.toString('ascii', offset + 4, offset + 8);
    assert.ok(offset + length + 12 <= bytes.length, 'truncated PNG chunk');
    (chunks[type] ??= []).push(bytes.subarray(offset + 8, offset + 8 + length));
    offset += length + 12;
}
assert.equal(chunks.IHDR[0].toString('hex'), '00000003000000020403000000');
assert.equal(chunks.PLTE[0].toString('hex'), '000000ffffff00ff000000ffff0000ffff00ff8000');
// Filter byte zero, then two packed pixels and one padded pixel per row.
assert.deepEqual([...inflateSync(Buffer.concat(chunks.IDAT))], [0, 0x01, 0x20, 0, 0x45, 0x60]);
console.log('Indexed PNG fixture passed');
