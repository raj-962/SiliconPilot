module adder_sub_16 (
    input  wire signed [15:0] a,
    input  wire signed [15:0] b,
    input  wire               sub_en,
    output wire signed [15:0] sum,
    output wire               overflow
);

    wire signed [15:0] b_mod;
    wire               carry_out;

    assign b_mod = b ^ {16{sub_en}};
    assign {carry_out, sum} = a + b_mod + sub_en;

    // Signed overflow detection
    assign overflow =
        (a[15] == b_mod[15]) && (sum[15] != a[15]);

endmodule
