import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const {AgentMotion}=await import('data:text/javascript;base64,'+Buffer.from(readFileSync(new URL('./deck_map.js',import.meta.url),'utf8')).toString('base64'));
const person=(id,position,extra={})=>({id,position,agent_type:'engaged_sorter',travelling:true,...extra});
const frame=(minute,people,epoch=0)=>({minute,people,epoch});
const motion=new AgentMotion(frame(0,[person(1,[0,0]),person(2,[10,0])]));
motion.setFrame(frame(1,[person(2,[12,0]),person(1,[1,1],{motion:[[0,0],[1,0],[1,1]]})]),1000,0);
let sample=motion.sample(500);
assert.deepEqual(sample.people.find(p=>p.id===1).position,[1,0]); // follow corner
assert.deepEqual(sample.people.find(p=>p.id===2).position,[11,0]); // reordered IDs
const before=sample.people.find(p=>p.id===1).position;
motion.setFrame(frame(2,[person(1,[2,1],{motion:[[1,1],[2,1]],travelling:false})]),1000,500);
assert.deepEqual(motion.sample(500).people[0].position,before); // interrupted animation
assert.equal(motion.sample(1000).occupancy.length,0); // don't count arrival twice
assert.equal(motion.sample(1500).occupancy[0].count,1);
assert.equal(motion.sample(1500).people.length,0);
motion.setFrame(frame(3,[person(1,[3,1],{exited:true,motion:[[2,1],[3,1]]})]),1000,1500);
assert.equal(motion.sample(1750).people.length,1);
assert.equal(motion.sample(2500).people.length,0);
motion.setFrame(frame(0,[person(1,[20,20])],1),1000,2600);
assert.deepEqual(motion.sample(2600).people[0].position,[20,20]); // reset snaps
motion.setFrame(frame(1,[person(1,[21,20])],1),1000,2700);
motion.settle();
assert.deepEqual(motion.sample(2700).people[0].position,[21,20]);
assert.equal(motion.sample(2700).animating,false);
motion.setFrame(frame(2,[person(1,[22,20])],1),0,2800);
assert.deepEqual(motion.sample(2800).people[0].position,[22,20]); // reduced motion
console.log('Motion checks passed: corners, IDs, interruption, arrivals, exits, reset, pause, reduced motion.');
