const inputs={stress:0.3,target:380000,slots:3,efficacy:1,penalty:100000};
const result=RenewalModel.run(inputs);
console.log(JSON.stringify({version:'demo-1',asOf:'2026-12-17',inputs,result},null,2));
