`timescale 1ns/1ps
// -----------------------------------------------------------------------------
// Self-checking testbench for calculator_top
//
// Machine-readable output (parsed by src/runner/verify.py):
//   TB_SUMMARY tests=<N> pass=<P> fail=<F>
//   TB_RESULT: PASS | FAIL
//
// Opcodes: 00 = ADD, 01 = SUB, 10 = DIV, 11 = MUL
// Stimulus is driven on the falling clock edge so it never races the DUT.
// -----------------------------------------------------------------------------
module tb_calculator_top;

    reg         clk;
    reg         reset;
    reg         start;
    reg  [1:0]  opcode;
    reg  [15:0] operand_a;
    reg  [15:0] operand_b;

    wire [15:0] result;
    wire        done;
    wire        error;
    wire        overflow;

    calculator_top DUT (
        .clk(clk), .reset(reset), .start(start), .opcode(opcode),
        .operand_a(operand_a), .operand_b(operand_b),
        .result(result), .done(done), .error(error), .overflow(overflow)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;                       // 100 MHz simulation clock

`ifndef NO_VCD
    initial begin
        $dumpfile("calculator_wave.vcd");
        $dumpvars(0, tb_calculator_top);
    end
`endif

    integer n_tests;
    integer n_pass;
    integer n_fail;
    integer i;

    localparam OP_ADD = 2'b00, OP_SUB = 2'b01, OP_DIV = 2'b10, OP_MUL = 2'b11;
    localparam MAX_WAIT = 64;                   // cycles allowed per operation

    // Result observed when `done` was first seen
    reg [15:0] got_result;
    reg        got_error;
    reg        got_overflow;
    reg        timed_out;

    // ---------------------------------------------------------------- helpers
    task do_reset;
    begin
        @(negedge clk);
        reset = 1'b1; start = 1'b0;
        repeat (3) @(negedge clk);
        reset = 1'b0;
        repeat (2) @(negedge clk);
    end
    endtask

    // Launch one operation and capture the outputs at `done`.
    task launch;
        input [15:0] a;
        input [15:0] b;
        input [1:0]  op;
        integer cyc;
    begin
        timed_out = 1'b0;
        @(negedge clk);
        operand_a = a; operand_b = b; opcode = op; start = 1'b1;
        cyc = 0;
        @(posedge clk);
        while (!done && cyc < MAX_WAIT) begin
            @(posedge clk);
            cyc = cyc + 1;
        end
        if (!done) timed_out = 1'b1;
        @(negedge clk);
        got_result   = result;
        got_error    = error;
        got_overflow = overflow;
        start = 1'b0;
        repeat (3) @(negedge clk);              // let the FSM return to IDLE
    end
    endtask

    task record;
        input ok;
        input [383:0] name;
    begin
        n_tests = n_tests + 1;
        if (ok) n_pass = n_pass + 1;
        else begin
            n_fail = n_fail + 1;
            $display("FAIL: %0s", name);
        end
    end
    endtask

    // Check ADD / SUB / MUL against an integer reference model.
    task check_arith;
        input [15:0]  a;
        input [15:0]  b;
        input [1:0]   op;
        input [383:0] name;
        integer sa, sb, full;
        reg [15:0] exp_res;
        reg        exp_ovf;
        reg        ok;
    begin
        sa = $signed(a);
        sb = $signed(b);
        case (op)
            OP_ADD: full = sa + sb;
            OP_SUB: full = sa - sb;
            default: full = sa * sb;            // OP_MUL
        endcase
        exp_res = full[15:0];
        exp_ovf = (full > 32767) || (full < -32768);
        launch(a, b, op);
        ok = !timed_out && (got_result === exp_res) && (got_overflow === exp_ovf) && (got_error === 1'b0);
        if (!ok)
            $display("  %0s: a=%0d b=%0d op=%b exp=%0d/ovf%b got=%0d/ovf%b err=%b timeout=%b",
                     name, sa, sb, op, $signed(exp_res), exp_ovf,
                     $signed(got_result), got_overflow, got_error, timed_out);
        record(ok, name);
    end
    endtask

    // Check DIV: truncating signed division; divide-by-zero must raise `error`.
    task check_div;
        input [15:0]  a;
        input [15:0]  b;
        input [383:0] name;
        integer sa, sb, q;
        reg [15:0] exp_res;
        reg        exp_ovf;
        reg        ok;
    begin
        sa = $signed(a);
        sb = $signed(b);
        launch(a, b, OP_DIV);
        if (sb == 0) begin
            ok = !timed_out && (got_error === 1'b1);
            if (!ok) $display("  %0s: expected error flag, got err=%b timeout=%b", name, got_error, timed_out);
        end else begin
            q = sa / sb;                        // Verilog integer division truncates toward zero
            exp_res = q[15:0];
            exp_ovf = (sa == -32768) && (sb == -1);
            ok = !timed_out && (got_result === exp_res) && (got_overflow === exp_ovf) && (got_error === 1'b0);
            if (!ok)
                $display("  %0s: a=%0d b=%0d exp=%0d/ovf%b got=%0d/ovf%b err=%b timeout=%b",
                         name, sa, sb, $signed(exp_res), exp_ovf,
                         $signed(got_result), got_overflow, got_error, timed_out);
        end
        record(ok, name);
    end
    endtask

    // After an operation the result register must stay stable while idle.
    task check_idle_stable;
        input [383:0] name;
        reg [15:0] prev_res;
        reg ok;
    begin
        prev_res = result;
        repeat (40) @(negedge clk);
        ok = (result === prev_res) && (done === 1'b0);
        if (!ok) $display("  %0s: result changed while idle (%0d -> %0d), done=%b",
                          name, $signed(prev_res), $signed(result), done);
        record(ok, name);
    end
    endtask

    // ---------------------------------------------------------------- watchdog
    initial begin
        #5_000_000;
        $display("TB_SUMMARY tests=%0d pass=%0d fail=%0d", n_tests, n_pass, n_fail + 1);
        $display("TB_RESULT: FAIL (watchdog timeout)");
        $finish;
    end

    // ---------------------------------------------------------------- stimulus
    reg [15:0] ra, rb;
    integer seed;
    initial begin
        n_tests = 0; n_pass = 0; n_fail = 0;
        reset = 1'b1; start = 1'b0; opcode = 2'b00; operand_a = 16'd0; operand_b = 16'd0;
        got_result = 16'd0; got_error = 1'b0; got_overflow = 1'b0; timed_out = 1'b0;
        do_reset;

        // ---- directed: basic arithmetic
        check_arith(16'd100, 16'd50,  OP_ADD, "ADD basic");
        check_arith(16'd200, 16'd150, OP_SUB, "SUB basic");
        check_arith(16'd25,  16'd4,   OP_MUL, "MUL basic");
        check_div  (16'd120, 16'd10,          "DIV basic");

        // ---- directed: signed arithmetic
        check_arith(16'hFFEC, 16'h0005, OP_ADD, "ADD signed");
        check_arith(16'hFFEC, 16'h0005, OP_SUB, "SUB signed");
        check_arith(16'hFFEC, 16'h0005, OP_MUL, "MUL signed");
        check_div  (16'hFFEC, 16'h0005,         "DIV signed neg/pos");
        check_div  (16'd100,  16'hFFF6,         "DIV signed pos/neg");
        check_div  (16'hFF9C, 16'hFFF6,         "DIV signed neg/neg");

        // ---- directed: overflow corners
        check_arith(16'sd32760, 16'sd10,    OP_ADD, "ADD overflow +");
        check_arith(16'h8000,   16'hFFFF,   OP_ADD, "ADD overflow -");
        check_arith(16'h8000,   16'sd1,     OP_SUB, "SUB overflow");
        check_arith(16'sd300,   16'sd300,   OP_MUL, "MUL overflow");
        check_arith(16'h8000,   16'h8000,   OP_MUL, "MUL min*min");
        check_div  (16'h8000,   16'hFFFF,           "DIV min/-1 overflow");

        // ---- directed: divider back-to-back (regression for stale `done`)
        check_div  (16'd1000, 16'd7,  "DIV #1 of back-to-back");
        check_div  (16'd999,  16'd3,  "DIV #2 of back-to-back");
        check_div  (16'd50,   16'd5,  "DIV #3 of back-to-back");

        // ---- directed: divide by zero, then a normal divide
        check_div  (16'd120, 16'd0,   "DIV by zero");
        check_div  (16'd84,  16'd7,   "DIV after div-by-zero");
        check_idle_stable("result stable while idle");

        // ---- mixed sequence: add after div must not be clobbered
        check_div  (16'd600, 16'd6,   "DIV before ADD");
        check_arith(16'd1, 16'd2, OP_ADD, "ADD after DIV");
        check_idle_stable("result stable after ADD following DIV");

        // ---- reset in the middle of a divide, then recover
        @(negedge clk);
        operand_a = 16'd1234; operand_b = 16'd5; opcode = OP_DIV; start = 1'b1;
        repeat (6) @(negedge clk);
        start = 1'b0;
        do_reset;
        check_div  (16'd77, 16'd7,    "DIV after mid-op reset");

        // ---- random regression with fixed seed (reproducible)
        seed = 32'd20261031;
        for (i = 0; i < 200; i = i + 1) begin
            ra = $random(seed);
            rb = $random(seed);
            check_arith(ra, rb, i % 3 == 0 ? OP_ADD : (i % 3 == 1 ? OP_SUB : OP_MUL), "random arith");
            if (rb != 16'd0) check_div(ra, rb, "random div");
        end

        $display("TB_SUMMARY tests=%0d pass=%0d fail=%0d", n_tests, n_pass, n_fail);
        if (n_fail == 0) $display("TB_RESULT: PASS");
        else             $display("TB_RESULT: FAIL");
        $finish;
    end

endmodule
