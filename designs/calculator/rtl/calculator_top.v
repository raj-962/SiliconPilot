module calculator_top (
    input  wire        clk,
    input  wire        reset,
    input  wire        start,
    input  wire [1:0]  opcode,
    input  wire [15:0] operand_a,
    input  wire [15:0] operand_b,

    output wire [15:0] result,
    output wire        done,
    output wire        error,
    output wire overflow
    

);


    //////////////////////////////////////////////////////
    // Internal Wires
    //////////////////////////////////////////////////////
    wire add_en, sub_en, mul_en, div_en;
    wire load_en;

    wire signed [15:0] a_reg, b_reg;
    wire [15:0] addsub_out;
    wire signed [15:0] mul_out;
    wire [15:0] div_out;

    wire div_done;
    wire div_error;

    wire result_load;
    wire [15:0] final_result;

    //////////////////////////////////////////////////////
    // Operand Registers
    //////////////////////////////////////////////////////
    operand_reg u_op_a (
        .clk(clk),
        .reset(reset),
        .load_en(load_en),
        .in_data(operand_a),
        .out_data(a_reg)
    );

    operand_reg u_op_b (
        .clk(clk),
        .reset(reset),
        .load_en(load_en),
        .in_data(operand_b),
        .out_data(b_reg)
    );

    //////////////////////////////////////////////////////
    // Add/Sub Block
    //////////////////////////////////////////////////////
    wire addsub_overflow;

adder_sub_16 u_addsub (
    .a(a_reg),
    .b(b_reg),
    .sub_en(sub_en),
    .sum(addsub_out),
    .overflow(addsub_overflow)
);

    //////////////////////////////////////////////////////
    // Multiplier
    //////////////////////////////////////////////////////
    wire signed [31:0] mul_full;
wire               mul_overflow;

assign mul_full = a_reg * b_reg;

// Lower 16 bits used as result
assign mul_out = mul_full[15:0];

// Overflow detection:
// Upper 16 bits must equal sign extension of bit 15
assign mul_overflow =
    (mul_full[31:16] != {16{mul_full[15]}});


    //////////////////////////////////////////////////////
    // Divider (Sequential)
    //////////////////////////////////////////////////////
   wire signed [15:0] signed_a = a_reg;
wire signed [15:0] signed_b = b_reg;

wire sign_a = signed_a[15];
wire sign_b = signed_b[15];
wire result_sign = sign_a ^ sign_b;

wire [15:0] abs_a;
wire [15:0] abs_b;

assign abs_a = sign_a ? -signed_a : signed_a;
assign abs_b = sign_b ? -signed_b : signed_b;

   divider_16_seq u_div (
        .clk(clk),
        .reset(reset),
        .start(div_en),
        .dividend(abs_a),
        .divisor(abs_b),
        .quotient(div_out),
        .done(div_done),
        .error(div_error)
    );

wire signed [15:0] signed_div_out;

assign signed_div_out =
    result_sign ? -div_out : div_out;

wire div_overflow;

assign div_overflow =
    (signed_a == -16'sd32768) &&
    (signed_b == -16'sd1);

    //////////////////////////////////////////////////////
    // Result Selection
    //////////////////////////////////////////////////////
    assign final_result =
        (add_en || sub_en) ? addsub_out :
        (mul_en)           ? mul_out :
        (div_done)         ? signed_div_out :
                             16'd0;

    //////////////////////////////////////////////////////
    // Result Load Enable
    //////////////////////////////////////////////////////
    assign result_load =
        add_en || sub_en || mul_en || div_done;

    //////////////////////////////////////////////////////
    // Result Register
    //////////////////////////////////////////////////////
  reg overflow_reg;

  reg [15:0] result_reg_internal;

always @(posedge clk or posedge reset) begin
    if (reset) begin
        result_reg_internal <= 16'd0;
        overflow_reg        <= 1'b0;
    end
    else if (result_load) begin
        result_reg_internal <= final_result;

        // Capture overflow only for add/sub
        if (add_en || sub_en)
    overflow_reg <= addsub_overflow;
else if (mul_en)
    overflow_reg <= mul_overflow;
else if (div_done)
    overflow_reg <= div_overflow;

else
    overflow_reg <= 1'b0;

    end
end

assign result   = result_reg_internal;
assign overflow = overflow_reg;


    //////////////////////////////////////////////////////
    // FSM Controller
    //////////////////////////////////////////////////////
    controller_fsm u_fsm (
        .clk(clk),
        .reset(reset),
        .start(start),
        .opcode(opcode),
        .div_done(div_done),
        .div_error(div_error),

        .add_en(add_en),
        .sub_en(sub_en),
        .mul_en(mul_en),
        .div_en(div_en),
        .load_en(load_en),
        .done(done),
        .error(error)
    );

  

endmodule
