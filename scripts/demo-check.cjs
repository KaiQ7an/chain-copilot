const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true});
 try {
 const page=await browser.newPage({viewport:{width:1440,height:960}});
 const errors=[];
 page.setDefaultTimeout(9000);
 page.on("pageerror",e=>errors.push(e.message));
 await page.route("**/*",route=>new URL(route.request().url()).hostname==="127.0.0.1"?route.continue():route.abort());
 const solve=()=>page.waitForResponse(res=>res.url().endsWith("/api/optimize/batch") && res.ok());
 const initial=solve();
 await page.goto("http://127.0.0.1:5173");
 const review=page.getByTestId("review");
 await review.waitFor();
 assert.equal((await (await initial).json()).cp_sat.expected_savings_usd,25.11);
 assert.match(await review.innerText(),/OPTIMAL/);
 await review.locator("summary").click();
 assert.equal(await review.locator("details b").count(),30);
 for (const [i,status,gain] of [[1,"OPTIMAL",47.86],[2,"INFEASIBLE",null],[0,"OPTIMAL",0]]){
   const response=solve();
   await page.getByTestId("day-"+i).click();
   const data=await (await response).json();
   await review.getByText(new RegExp(status)).first().waitFor();
   assert.equal(data.status,status);
   assert.equal(data.combinatorial_gain_vs_strong_greedy_usd,gain);
   if(gain!=null) assert.ok((await review.innerText()).includes("$"+gain.toFixed(2)));
   else await page.getByText(/17 booked vs 8 slots/).waitFor();
   console.log(i,status,gain,data.batch_size);
 }
 const shifts=page.getByTestId("dispatch");
 await shifts.locator("button").first().click();
 const waves=page.getByTestId("waves");
 await waves.getByText(/INFEASIBLE/).waitFor();
 await shifts.getByTestId("plan-protected").click();
 assert.equal(await waves.getByText(/OPTIMAL/).count(),3);
 await waves.locator("summary").first().click();
 assert.match(await waves.innerText(),/SLA/);
 console.log("October 24: reserve restores three feasible shifts");
 assert.deepEqual(errors,[]);
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
