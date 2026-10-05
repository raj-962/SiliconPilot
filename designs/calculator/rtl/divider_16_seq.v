module divider_16_seq (
    input  wire        clk,
    input  wire        reset,
    input  wire        start,
    input  wire [15:0] dividend,
    input  wire [15:0] divisor,
    output reg  [15:0] quotient,
    output reg         done,
    output reg         error
);

    // Sequential restoring divider: one quotient bit per clock, 16 cycles per divide.

    reg [15:0] Q, R, D;
    reg [4:0]  bit_cnt;  // counts 16 down to 0
    reg        busy;

    // One restoring-division step, computed combinationally so that every register
    // below is assigned only with non-blocking assignments (<=). The earlier version
    // mixed blocking and non-blocking assignments to R, Q and bit_cnt, which Verilator
    // rejects as BLKANDNBLK and which stopped the OpenLane flow at its lint step.
    wire [15:0] r_shift  = {R[14:0], Q[15]};         // shift next dividend bit into remainder
    wire        r_ge_d   = (r_shift >= D);           // does the divisor fit?
    wire [15:0] r_next   = r_ge_d ? (r_shift - D) : r_shift;
    wire [15:0] q_next   = {Q[14:0], r_ge_d};        // shift in the new quotient bit
    wire [4:0]  cnt_next = bit_cnt - 5'd1;

    always @(posedge clk) begin
        if (reset) begin
            quotient <= 16'd0;
            done     <= 1'b0;
            error    <= 1'b0;
            Q        <= 16'd0;
            R        <= 16'd0;
            D        <= 16'd0;
            bit_cnt  <= 5'd0;
            busy     <= 1'b0;
        end else begin
            // FIX: `done` is a one-cycle pulse. It used to stay high forever, so the
            // next divide finished instantly with a stale quotient.
            done <= 1'b0;
            // FIX: ignore `start` while `done` is high. The FSM keeps div_en asserted
            // for one extra cycle after completion, which used to launch a second, redundant
            // divide whose late result overwrote the result register.
            if (start && !busy && !done) begin
                // Check divide by zero
                if (divisor == 16'd0) begin
                    error <= 1'b1;
                    done  <= 1'b1;
                end else begin
                    busy     <= 1'b1;
                    bit_cnt  <= 5'd16;
                    Q        <= dividend;
                    D        <= divisor;
                    R        <= 16'd0;
                    error    <= 1'b0;
                end
            end else if (busy) begin
                R       <= r_next;
                Q       <= q_next;
                bit_cnt <= cnt_next;
                if (cnt_next == 5'd0) begin
                    busy     <= 1'b0;
                    quotient <= q_next;
                    done     <= 1'b1;
                end
            end
        end
    end
endmodule
